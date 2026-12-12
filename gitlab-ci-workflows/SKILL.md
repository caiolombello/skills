---
name: gitlab-ci-workflows
description: "Use when designing, auditing, or debugging GitLab CI/CD: .gitlab-ci.yml, included templates, runners, rules/DAG, caches, artifacts, cloud auth, scans, and deployments. For GitHub Actions, use its dedicated skill."
---

# GitLab CI/CD Workflows

GitLab CI is the other half of the "modern CI/CD on Git" universe — different vocabulary from GitHub Actions, same underlying concerns: security, speed, readability, determinism.

This skill is GitLab-specific. For GitHub, see [`github-actions-workflows`](../github-actions-workflows). For general CI/CD concepts (stages, gates, artifact promotion) see [`deploy-safety`](../deploy-safety).

## Golden rules

1. **Use `rules:` for everything, not `only/except`.** `only/except` is legacy.
2. **Use `needs:` to make the pipeline a DAG.** Default stage-based ordering is serial; `needs:` unlocks parallelism.
3. **`image:` pinned by digest.** Tags are mutable; digests are not. Applies to both `image:` and `services:`. Resolve digests yourself; never paste one you did not resolve.
4. **OIDC for cloud auth.** Never long-lived cloud keys in CI variables. GitLab ID tokens federate to AWS / GCP / Azure / Vault.
5. **Protected variables on protected branches only.** `masked` + `protected` is the minimum; never mask a short secret (<8 chars).
6. **`include:` / `extends:` / CI/CD components for reuse.** Copy-paste pipeline YAML is a bug.
7. **`dependencies:` / `needs:` is not artifacts.** Understand what is cache, what is artifact, what crosses job boundaries.
8. **Use merge-request pipelines for PR CI**, not branch pipelines (keeps feedback on the MR and avoids double-runs).

## Minimum viable pipeline

```yaml
# .gitlab-ci.yml
workflow:
  rules:
    # MR pipelines for MRs, branch pipelines only for the default branch + tags.
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
    - if: $CI_COMMIT_TAG
    - when: never

stages: [build, test, scan, deploy]

variables:
  FF_USE_FASTZIP: "true"
  FF_NETWORK_PER_BUILD: "true"
  GIT_STRATEGY: fetch
  GIT_DEPTH: "20"                    # shallow for speed; raise it (or fetch history) if a job diffs against the target branch

.cache_pnpm: &cache_pnpm
  key:
    files: [pnpm-lock.yaml]
  paths:
    - .pnpm-store/                   # requires `pnpm config set store-dir .pnpm-store` (see jobs), else the cache stays empty
  policy: pull-push

lint:
  stage: test
  image: node:<x.y.z>-bookworm-slim@sha256:<digest>
  cache:
    <<: *cache_pnpm                  # optional package-download cache only
  script:
    - corepack enable
    - pnpm config set store-dir .pnpm-store
    - pnpm install --frozen-lockfile
    - pnpm lint

unit-test:
  stage: test
  image: node:<x.y.z>-bookworm-slim@sha256:<digest>
  cache:
    <<: *cache_pnpm                  # cache miss remains correct; install from lockfile
  script:
    - corepack enable
    - pnpm config set store-dir .pnpm-store
    - pnpm install --frozen-lockfile
    - pnpm test --reporter=junit --outputFile=reports/junit.xml
  artifacts:
    when: always
    paths: [reports/]
    reports:
      junit: reports/junit.xml
    expire_in: 14 days
```

Highlights:
- `workflow.rules` controls when the whole pipeline runs. Prevents the classic "duplicate pipeline on branch + MR" problem.
- `lint` and `unit-test` install dependencies from the lockfile in their own job; the optional package-store cache only improves download speed and is not a required handoff.
- Images pinned with `@sha256:<digest>` (paste the real digest).
- Add `interruptible: true` under `default:` (see [references/reuse-and-layout.md](references/reuse-and-layout.md)) so a fresh push cancels an in-flight pipeline on the same MR.
- Cache key is file-hash-based; invalidates automatically when the lockfile changes.

## `rules:` — the new way

`only/except` is legacy. Use `rules:` everywhere.

```yaml
.deploy-prod-rules: &deploy-prod-rules
  rules:
    - if: $CI_COMMIT_BRANCH == "main"
      when: manual                   # human-approved deploy
    - when: never

deploy:prod:
  stage: deploy
  script: ./ci/scripts/deploy.sh prod
  environment:
    name: production
    url: https://api.example.com
  <<: *deploy-prod-rules
```

More patterns (changes filters, default branch or tag) and parent-child pipelines: [references/parent-child-and-rule-patterns.md](references/parent-child-and-rule-patterns.md).

### Don't

```yaml
# Legacy — avoid
only:
  - main
except:
  - schedules
```

Mixing `rules:` and `only/except` in the same job fails. Pick rules.

## `needs:` — DAG pipelines

By default jobs within a stage run in parallel; stages run serially. `needs:` breaks out of stage ordering for a DAG — often halves pipeline duration.

```yaml
build:frontend:
  stage: build
  script: pnpm build:web

build:api:
  stage: build
  script: pnpm build:api

deploy:web:
  stage: deploy
  needs: [build:frontend]            # does NOT wait for build:api
  script: ./deploy-web.sh

deploy:api:
  stage: deploy
  needs: [build:api]
  script: ./deploy-api.sh
```

Rules:
- `needs:` can cross stages backwards only (towards earlier stages).
- Without `needs:`, the job waits for every prior-stage job.
- `needs: []` means "run immediately at pipeline start".

## Caching vs artifacts — know the difference

| Feature | `cache:` | `artifacts:` |
|---------|----------|---------------|
| Purpose | Speed up subsequent jobs / pipelines | Carry files from one job to the next, or publish |
| Lifetime | Per cache key, persisted by runner | Per pipeline, downloadable |
| Scope | Optimisation; can miss | Contract; must exist |
| Paths | Dependency caches, tool downloads | Build output, test reports, binaries |
| Invalidation | Cache key (lockfile hash) | N/A (artifact is per run) |

**Rule**: if the next job *requires* the file, it is an artifact. If the file *merely speeds things up* it is a cache.

Do not rely on cache availability to provide `node_modules/` or another required job input. GitLab explicitly treats cache as an optimization that can miss; install from the lockfile in each isolated consumer job, or publish required generated outputs as artifacts.

See GitLab's [cache availability guidance](https://docs.gitlab.com/ci/caching/) and [job artifact guidance](https://docs.gitlab.com/ci/jobs/job_artifacts/) for the current cache and handoff contract.

### Cache keys

```yaml
cache:
  key:
    files:
      - pnpm-lock.yaml
      - .nvmrc
  paths:
    - .pnpm-store/
  policy: pull-push
```

- `files:` keys on the hash of these files. Lockfile change → cache invalidation.
- Cache package-manager download stores where supported; do not cache `node_modules/` as a required cross-job handoff. Each isolated job should install from the lockfile.
- `policy: pull` for read-only consumers; `pull-push` for jobs that may refresh the optional cache.
- Avoid `policy: push` on everything — causes concurrent overwrites.

## OIDC cloud authentication

Use provider federation with narrowly scoped trust claims; do not place long-lived cloud keys in CI variables. Detailed AWS, GCP, and Vault patterns are in [references/oidc-cloud-auth.md](references/oidc-cloud-auth.md). Bind trust to the exact project and protected ref/environment, keep token audience exact, and grant only the deployment permissions required.

## Protected variables and environments

- **CI/CD variables** — Settings → CI/CD → Variables.
- **Protected**: only available on protected branches / tags (default branch + tags by policy).
- **Masked**: value redacted from logs (keep <8 chars away; some chars fail masking).
- **Environment scope**: limit a variable to a specific environment (`production`).
- **File variables**: for multi-line secrets (certs, kubeconfig, etc.).

**Never** put long-lived cloud credentials in variables. Use OIDC (see above) or short-lived federated tokens.

### Environments and deploy approvals

```yaml
deploy:prod:
  stage: deploy
  environment:
    name: production
    url: https://api.example.com
    deployment_tier: production
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
      when: manual                   # human approval
```

Protected environments in the project settings:
- Required reviewers / groups.
- Allowed to deploy: specific maintainers.
- Approval rules (Ultimate tier).

## Which reference to load

| Situation | Read |
|-----------|------|
| Splitting `.gitlab-ci.yml` into files, `include:`/`extends:`, CI/CD components with `spec:inputs` | [references/reuse-and-layout.md](references/reuse-and-layout.md) |
| Cloud auth detail (AWS, GCP, Vault) | [references/oidc-cloud-auth.md](references/oidc-cloud-auth.md) |
| Monorepo child pipelines, extra `rules:` patterns | [references/parent-child-and-rule-patterns.md](references/parent-child-and-rule-patterns.md) |
| JUnit/coverage/scan report artifacts, built-in SAST/secret/dependency/container scanning | [references/security-and-reports.md](references/security-and-reports.md) |
| Runners, building images without privileged DinD (Kaniko is archived), speed and cost | [references/runners-and-image-builds.md](references/runners-and-image-builds.md) |

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|--------------|
| `only/except` everywhere | Legacy; inconsistent with `rules:` behavior |
| `image: node:latest` | Mutable; reproducibility gone |
| Secrets stored as plain CI variables | Long-lived cloud keys leak; logs leak |
| Single 300-line `.gitlab-ci.yml` | Hard to review; copy-paste across services |
| No `workflow.rules` | Double pipelines on branch + MR |
| Serial stages without `needs:` | Pipeline slower than necessary |
| `allow_failure: true` on a blocking check | Hides regressions |
| `retry:` on everything | Masks flaky tests; costs minutes |
| Cache without a lockfile hash key | Stale deps; mysterious failures |
| `dind` (Docker-in-Docker) with `privileged: true` | Security + cost; BuildKit rootless or Buildah usually wins |
| New pipelines on the archived Kaniko image | No security fixes since June 2025 |
| `ref:` on imported templates is `master` | Mutable; upstream change breaks your pipeline silently |
| Protected variables exposed to all branches | Secrets leak via MR from a fork or branch |

## Interaction with other skills

- [`deploy-safety`](../deploy-safety) — canary / feature-flag / rollback discipline. GitLab is the plumbing; `deploy-safety` is the shape.
- [`container-image-hardening`](../container-image-hardening) — image supply chain; plug in at the `build:image` job.
- [`security-hardening`](../security-hardening) — app-layer security. Pair with GitLab's SAST / Secret Detection / Dep Scan templates.
- [`pass-cli-secrets`](../pass-cli-secrets) — broader secret hygiene; GitLab side is OIDC + Vault or AWS Secrets Manager via assume-role.
- [`kubectl-workflows`](../kubectl-workflows) + [`helm-workflows`](../helm-workflows) — where deploy jobs land on K8s.
- [`github-actions-workflows`](../github-actions-workflows) — companion skill, different host. Most concepts map.
- [`gh-cli-workflows`](../gh-cli-workflows) — not directly applicable; GitLab has `glab` CLI which follows similar multi-account patterns.
- [`observability`](../observability) — the SLO gates that a deploy stage reads.

## Verification checklist

Every pipeline should satisfy:

- [ ] `workflow.rules` avoids double pipelines on branch + MR.
- [ ] All `image:` / `services:` pinned by digest.
- [ ] `include:` templates pinned by Git ref / tag / SHA.
- [ ] `rules:` everywhere (no `only/except`).
- [ ] `needs:` used to parallelize where jobs are independent.
- [ ] Secrets protected + masked; sensitive variables scoped to protected branches / environments.
- [ ] OIDC federated auth for cloud deploys (no long-lived cloud keys).
- [ ] Production deploys gated by `environment:` + protected environment approval.
- [ ] Cache keys include the lockfile hash; `policy` matches the job's role (install vs consumer).
- [ ] Artifacts retention set; old artifacts pruned.
- [ ] Built-in security templates (SAST / Secret / Dependency / Container) included for the languages in use.
- [ ] No `privileged: true` / `dind` unless justified; prefer BuildKit rootless or Buildah, not archived Kaniko.
- [ ] `interruptible: true` on jobs where cancellation on a new push is OK.
- [ ] Timeouts set per job; `retry:` limited to runner-side flakes.
