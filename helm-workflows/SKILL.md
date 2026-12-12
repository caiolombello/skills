---
name: helm-workflows
description: Use when authoring Helm charts, installing/upgrading/rolling back releases, managing values hierarchies, or debugging stuck/failed Helm releases including Helmfile/ArgoCD values.
---
# Helm Workflows

Helm is the most common way to package, ship, and upgrade Kubernetes workloads. It is also the most common source of production surprises — because a `values.yaml` bump looks innocuous and a `helm upgrade` can silently rewrite 30 resources.

This skill covers safe **authoring** and safe **operation** of Helm releases. Underlying K8s discipline lives in [`kubectl-workflows`](../kubectl-workflows); progressive-rollout design in [`deploy-safety`](../deploy-safety); image supply chain in [`container-image-hardening`](../container-image-hardening).

## Golden rules

1. **Run `helm diff upgrade` before every non-trivial upgrade.** Read what changes *before* applying it, just like `terraform plan`. `helm template | kubectl diff` is not a substitute: it misses hooks, `lookup` results, and the live release state.
2. **Pin chart versions.** Never `helm install foo <repo>/foo` without `--version`. Chart upstreams change API.
3. **Pin image tags by digest** inside values. Tags are mutable.
4. **Values are a tree, not a pile.** Environment-specific values overlay the base — do not fork.
5. **Never store secrets in `values.yaml`**. Use `helm-secrets`, External Secrets, SOPS-encrypted values, or a secret manager (see [`pass-cli-secrets`](../pass-cli-secrets)).
6. **`helm upgrade` is destructive by default.** Deletions in templates translate to deletions in prod.
7. **Charts are contracts.** A chart you publish has users; treat breaking changes with semver + deprecation notes.

## Helm 3 vs Helm 4

Run `helm version` first; flags differ and a pasted command may fail on the other major.

| Need | Helm 3 | Helm 4 |
|------|--------|--------|
| Roll back automatically on failed upgrade | `--atomic` | `--rollback-on-failure` |
| Replace resources instead of patching | `--force` | `--force-replace` |
| Wait for readiness | `--wait` | `--wait[=watcher\|hookOnly\|legacy]` (bare `--wait` is `watcher`; omitted is `hookOnly`) |
| Adopt resources created outside Helm | `--take-ownership` (3.17+), or add ownership label/annotations by hand | `--take-ownership` (or by hand) |

Verify any other flag with `helm <command> --help` for the installed version. In Helm 4, `helm plugin install` verifies plugin signatures by default; follow the plugin's own README if an install is rejected.

## Chart authoring

Chart layout, `Chart.yaml`, `values.yaml` and schema, templates, labels, the `checksum/config` trick, subcharts and library charts are in [references/chart-authoring.md](references/chart-authoring.md). Load it when creating or changing a chart.

Non-negotiables when authoring: standard `app.kubernetes.io/*` labels; selector labels immutable across upgrades; `checksum/config` on every ConfigMap/Secret the Pod reads; secure-by-default security context; no secrets in default values.

## Local validation — `lint`, `template`, `test`

```bash
# Syntax + best-practice checks.
helm lint ./mychart --values ./environments/prod/values.yaml

# Render locally and validate against Kubernetes schemas.
helm template api ./mychart --values ./environments/prod/values.yaml \
  | kubeconform -strict -summary

# Run chart tests on a live cluster (after install).
helm test api -n prod
```

Run `helm lint` + `helm template` in CI on every PR touching the chart.

## `helm-diff` — mandatory before upgrade

The [`helm-diff`](https://github.com/databus23/helm-diff) plugin shows what a `helm upgrade` would change. **Use it on every non-trivial release.**

```bash
# Install the plugin
helm plugin install https://github.com/databus23/helm-diff

# Diff current release vs the upgrade
helm diff upgrade api ./mychart \
  --namespace prod \
  --values ./environments/prod/values.yaml \
  --context 3 \
  --suppress-secrets
```

Read the diff. If any resource is being deleted and you did not expect that, stop and investigate.

## Upgrade discipline

Safe upgrade shape (Helm 3; for Helm 4 swap `--atomic` for `--rollback-on-failure`):

```bash
# When pulling from a repo or OCI registry, add --version <x.y.z> to pin the chart
# --atomic rolls back automatically on failure (Helm 3)
# --wait --timeout waits for readiness
# --history-max retains rollback history
helm upgrade api ./mychart \
  --namespace prod \
  --values ./environments/prod/values.yaml \
  --atomic \
  --wait --timeout 5m \
  --history-max 10
```

Flags:
- `--atomic` (Helm 3) / `--rollback-on-failure` (Helm 4) — on failure, roll back to the previous release automatically. **Always on for production.** Both imply a wait.
- `--wait` — wait for resources to become ready. Combined with readiness probes, this catches broken deploys at install time. Add `--wait-for-jobs` if Jobs gate readiness.
- `--timeout` — cap the wait. Match to the workload start time + margin.
- `--history-max` — retain previous releases so `helm rollback` can go back N steps. Default is 10.
- `--dry-run` — print what would be done. Useful but **inferior to `helm diff`** for upgrades.
- `--force` / `--force-replace` — see anti-patterns; not a way past an upgrade error.

### Automatic rollback caveats

Automatic rollback restores the previous release manifest, but resources created outside the chart or by hooks may linger, and CRDs are never rolled back (see below). Know the blast radius before you press enter.

### CRDs

Helm installs CRDs from `crds/` once and **never upgrades or deletes them**; CRDs in `templates/` are handled like any resource but deleting them deletes every custom resource. Ship CRDs in a separate chart or apply them as a separate, reviewed step, and upgrade them before the chart that uses them.

### Rollback

```bash
helm history api -n prod
# REVISION  UPDATED    STATUS      CHART           APP VERSION  DESCRIPTION
# 12        ...        deployed    api-1.7.2       2025.04.18   Upgrade complete
# 11        ...        superseded  api-1.7.1       2025.04.10   Upgrade complete

helm rollback api 11 -n prod --wait
```

Rollback is a real release (it bumps the revision). Monitor after rollback just as you monitor after forward upgrade.

## Common `helm upgrade` failures

| Error | Cause | Fix |
|-------|-------|-----|
| `immutable field: spec.selector` | Selector labels changed | Never change `selectorLabels`. Revert selector change; add a new deployment if needed. |
| `release has no deployed releases` | No revision is currently marked deployed | Inspect `helm status`/`helm history` and live resource ownership first. If this was an initial install, decide whether to clean up any created resources under a scoped recovery plan; do not assume uninstall/reinstall is harmless. |
| `UPGRADE FAILED: another operation (install/upgrade/rollback) is in progress` | Previous operation may still be running or the release is left in a pending state | Stop concurrent writers. Inspect `helm status <release> -n <namespace>`, `helm history <release> -n <namespace>`, workload/job status, and scoped Kubernetes events. If a prior deployed revision exists and is known healthy, use supported `helm rollback <release> <revision> -n <namespace> --wait` and monitor it. Preserve Helm's release Secrets; do not edit or delete them as routine recovery. |
| `context deadline exceeded` | `--wait` timed out | Check readiness probes; check events; raise `--timeout` only if justified by workload size. |
| `invalid ownership metadata; ... missing key "app.kubernetes.io/managed-by": must be set to "Helm"` (or `meta.helm.sh/release-name`) | Resource exists but was created outside this release | Adopt it: set label `app.kubernetes.io/managed-by=Helm` and annotations `meta.helm.sh/release-name` and `meta.helm.sh/release-namespace` on the live object (or use `--take-ownership` on Helm 3.17+ / Helm 4), then re-run the diff. Do not delete and recreate a production resource to get past this. |

If no healthy revision exists or the release remains pending, treat recovery as an incident: stop automation that could mutate the release, preserve release storage and evidence, capture Helm/Kubernetes versions and status/history, and consult the matching Helm-version documentation or support path. Any manual release-storage repair requires a case-specific recovery plan, verified backup, explicit authorization, and post-recovery status/history validation; there is no generic safe secret-edit/delete command.

## Values hierarchy and multi-release orchestration

Keep one chart and overlay short environment-specific values; do not fork a chart per environment. Repository layout, Helmfile, and pull-based GitOps examples are in [references/multi-environment-values.md](references/multi-environment-values.md). Keep secrets out of ordinary values files and review the rendered diff for the exact target before applying.

## Secrets — never in values.yaml

Options:

1. **External Secrets Operator** — references AWS Secrets Manager / SSM / Vault / etc. Best for most cloud envs.
2. **SOPS + helm-secrets plugin** — encrypt values files with age / KMS / PGP; `helm secrets upgrade ...` decrypts at apply time.
3. **SealedSecrets** — client-side encrypted Secrets committed to git; controller decrypts in-cluster.
4. **Vault Agent Injector** — sidecar injects secrets as files at pod start.

Whatever you pick, **reference a Secret by name from values.yaml** — never inline the secret.

See [`pass-cli-secrets`](../pass-cli-secrets) for the broader picture.

## Subcharts, publishing, GitOps

- Subchart pinning, `Chart.lock`, library charts: [references/chart-authoring.md](references/chart-authoring.md).
- OCI publishing, chart signing, ArgoCD Application and sync-policy rules: [references/publishing-and-gitops.md](references/publishing-and-gitops.md). Load when publishing a chart or wiring a release into ArgoCD.
- Pick one source of truth per release: if ArgoCD/Flux owns it, do not also `helm upgrade` by hand.

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|-------------|
| `helm install foo <repo>/foo` without `--version` | Next chart release silently upgrades your install |
| Renaming `app.kubernetes.io/instance` across upgrades | Immutable selector error; or worse, Helm rewrites everything |
| Secrets in `values.yaml` committed to git | Self-explanatory |
| Forking the chart per environment | Two charts drift; fixes applied to one never reach the other |
| Skipping `helm diff` on prod upgrade | The bug is in the diff you did not read |
| `--force` / `--force-replace` to push past an upgrade error | Usually amplifies the damage |
| `--set` for complex values in CI | Shell quoting issues; prefer values files |
| Manually editing Helm-managed resources | Next `helm upgrade` fights you |
| No `revisionHistoryLimit` on Deployment | Rollback impossible |
| No `PodDisruptionBudget` on critical workloads | Node drain takes the service down |
| No `checksum/config` annotation | Config changes do not roll pods |
| Relying on Helm to upgrade CRDs | Neither `crds/` nor `templates/` gives safe upgrades; use a separate CRD chart or a reviewed `kubectl apply` step |
| Tight `livenessProbe` restarting on any blip | Restart storms |
| Subchart values not namespaced | Global collisions |
| `--wait` without a sensible `--timeout` | Hangs forever on broken Pods |

## Interaction with other skills

- [`kubectl-workflows`](../kubectl-workflows) — K8s safety; applies to every `kubectl` used to debug a Helm release.
- [`deploy-safety`](../deploy-safety) — Helm delivers pods, but the progressive-delivery / rollback-first shape lives in `deploy-safety`.
- [`container-image-hardening`](../container-image-hardening) — image pinning by digest, signing, SBOM. Helm references, does not replace.
- [`pass-cli-secrets`](../pass-cli-secrets) — where secrets live; Helm reads them by reference.
- [`terraform-iac-expert`](../terraform-iac-expert) — cluster and infra are Terraform, workloads are Helm. Keep the boundary clean.
- [`observability`](../observability) — chart should expose `ServiceMonitor`, dashboards, default alerts.
- [`github-actions-workflows`](../github-actions-workflows) / [`gitlab-ci-workflows`](../gitlab-ci-workflows) — CI that runs `helm lint`, `helm template | kubeconform`, `helm diff` on PRs, publishes charts on release.
- [`architecture-decision-records`](../architecture-decision-records) — decisions like "ArgoCD vs Flux vs Helmfile" warrant an ADR.

## Verification checklist

**Authoring a chart** (details in [references/chart-authoring.md](references/chart-authoring.md)):

- [ ] `Chart.yaml` has pinned `version`, `appVersion`, `kubeVersion`; `values.schema.json` exists for published charts.
- [ ] Standard labels via `_helpers.tpl`; `selectorLabels` immutable across upgrades.
- [ ] `maxUnavailable: 0`, distinct probes, `revisionHistoryLimit`, PDB, `checksum/config`.
- [ ] NetworkPolicy and non-root security context by default; no secrets in defaults.
- [ ] CRDs shipped and upgraded separately from the release.
- [ ] `helm lint` and `helm template | kubeconform -strict` pass; chart tests cover the smoke path.

**Operating a release:**

- [ ] `helm version` checked; flags match the installed major.
- [ ] `helm diff upgrade` reviewed before every non-trivial upgrade.
- [ ] Upgrade uses `--atomic` (Helm 3) or `--rollback-on-failure` (Helm 4) with `--wait --timeout <n>m` for production.
- [ ] Chart version pinned when installing from a repo; image tag pinned (prefer digest).
- [ ] Rollback command ready (`helm rollback <rel> <rev>`); `helm history` retained.
- [ ] No secrets in the values files in git.
- [ ] ArgoCD / Flux sync events monitored during and after the release.
