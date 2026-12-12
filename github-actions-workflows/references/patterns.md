# GitHub Actions patterns

Load when adding path filters, caching, matrices, composite actions or reusable workflows, environments, security scanning, branch protection, or tuning CI speed and cost.

SHAs in these snippets were resolved on 2026-12-12 (see the refresh note in `SKILL.md`); resolve the current ones before copying.

## Contents

- Path filters
- Caching
- Matrix builds
- Composite actions vs reusable workflows
- Environments and deploy approvals
- Security scanning as part of CI
- Branch protection
- Performance and cost

## Path filters — do not run everything on every change

```yaml
on:
  pull_request:
    paths:
      - 'apps/web/**'
      - '.github/workflows/ci-web.yml'
      - 'pnpm-lock.yaml'
```

For monorepos, path filters are the difference between 5-minute CI and 45-minute CI. Combine with separate workflows per package, or use a matrix driven by changed-files detection.

## Caching — right tool for the job

- **`actions/cache`** — for generic caches (Rust target dir, pip wheels, Go modules). Keys should be lockfile-hashed.
- **Setup-action caches** — `actions/setup-node` with `cache: pnpm`, `actions/setup-go` with `cache: true`. Built-in; usually better than rolling your own.
- **Docker build cache** — use `buildx` with `cache-from`/`cache-to` against GHCR or registry cache.

```yaml
- uses: actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9  # v6.1.0
  with:
    path: |
      ~/.cache/pip
      ~/.cache/pre-commit
    key: ${{ runner.os }}-py-${{ hashFiles('requirements.txt', '.pre-commit-config.yaml') }}
    restore-keys: |
      ${{ runner.os }}-py-
```

Rules:
- Cache keys include the lockfile hash so bumps invalidate.
- Restore keys allow partial hits during lockfile churn.
- Do not cache secrets or per-run artifacts.

## Matrix builds

```yaml
strategy:
  fail-fast: false
  matrix:
    os: [ubuntu-latest, macos-latest, windows-latest]
    node: ['22', '24']
    exclude:
      - os: windows-latest
        node: '22'
```

- `fail-fast: false` when you want to see **all** failures, not just the first.
- Use `exclude` / `include` for sparse matrices — better than a second workflow.
- Matrix size × job time = bill. Audit.

## Composite actions vs reusable workflows

### Composite action (`.github/actions/<name>/action.yml`)

Use for: small reusable block of steps within the same repo. Fast, no extra job boundary.

```yaml
# .github/actions/setup-toolchain/action.yml
name: Setup toolchain
description: pnpm + node + install
runs:
  using: composite
  steps:
    - uses: pnpm/action-setup@73e46992e05b19abd31f2f3c20e0e7370d762115  # v6.1.1
    - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce  # v7.2.0
      with:
        node-version-file: .nvmrc
        cache: pnpm
    - run: pnpm install --frozen-lockfile
      shell: bash
```

Use from a workflow:

```yaml
- uses: ./.github/actions/setup-toolchain
```

### Reusable workflow (`.github/workflows/<name>.yml` with `on: workflow_call`)

Use for: cross-repo reuse, or when you want the reused block to have its own job, runner, permissions, secrets.

```yaml
# .github/workflows/reusable-test.yml
on:
  workflow_call:
    inputs:
      node-version:
        type: string
        default: '24'
    secrets:
      NPM_TOKEN:
        required: false

jobs:
  test:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          persist-credentials: false
      - uses: pnpm/action-setup@73e46992e05b19abd31f2f3c20e0e7370d762115  # v6.1.1
      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce  # v7.2.0
        with:
          node-version: ${{ inputs.node-version }}
          cache: pnpm
      - run: pnpm install --frozen-lockfile
      - run: pnpm test
```

Consume:

```yaml
jobs:
  call-test:
    uses: your-org/ci-common/.github/workflows/reusable-test.yml@<40-char-commit-sha>  # v1.x.y
    with:
      node-version: '22'
    secrets:
      NPM_TOKEN: ${{ secrets.NPM_TOKEN }}   # pass only what the callee declares
```

Pin cross-repo reusable workflows to a full commit SHA (resolve it with `git ls-remote --tags`; `<40-char-commit-sha>` above is a placeholder). Same rule as third-party actions. Pass secrets explicitly; `secrets: inherit` is only acceptable inside one trusted org.

## Environments and deploy approvals

Use **environments** to gate production deploys:

```yaml
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: production
      url: https://api.example.com
```

In the repo settings → Environments → `production`:
- Required reviewers (humans who must approve each deploy).
- Deployment branches (only `main` can deploy to prod).
- Environment secrets scoped to the environment.
- Wait timer (optional: 5-minute cooling window).

Integrates with [`deploy-safety`](../../deploy-safety) — the environment approval is one of the release gates.

## Security scanning as part of CI

Bake these into a scheduled workflow + push events:

- **CodeQL** — `github/codeql-action`. First-party, supports many languages.
- **Dependency review** — `actions/dependency-review-action`. Fails PRs introducing known-vulnerable deps.
- **Trivy / Grype** — container image and filesystem scanning. See [`container-image-hardening`](../../container-image-hardening).
- **Gitleaks** — secret scanning in history and in PRs.

Example secret scan:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
  with:
    fetch-depth: 0                  # scan full history
    persist-credentials: false
- uses: gitleaks/gitleaks-action@e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e  # v3.0.0
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    GITLEAKS_LICENSE: ${{ secrets.GITLEAKS_LICENSE }}  # required for organization accounts only
```

## Branch protection — wire CI to enforcement

CI is only valuable if merges are blocked on it. Repo settings → Branches → `main`:
- Require status checks: the exact job names from your CI workflow (`lint`, `test`, `build`).
- Require branches to be up to date.
- Require review approvals (2 for prod-critical repos).
- Block force pushes.
- Do not allow bypass for admins on prod repos.

## Performance — make CI fast

- Split long workflows: `lint` + `test` + `build` as parallel jobs, not one sequential script.
- Cache aggressively (see above).
- Skip paths that do not matter for the current change.
- Use `ubuntu-latest` for most jobs; reserve `macos-latest` / `windows-latest` for actual platform coverage (they cost 10x and 2x respectively in minutes).
- Avoid `ubuntu-latest` + `uses: actions/setup-*` when a prebuilt Docker image would serve — prebuilt beats rebuild.
- Use `continue-on-error: true` sparingly and only for non-blocking checks; otherwise failures hide.

## Cost control

- Use `workflow_dispatch` for expensive one-offs instead of nightly crons.
- Kill in-flight PR runs on re-push via `concurrency`.
- Prune old artifacts with short `retention-days`.
- Review monthly: Organization → Billing → Actions usage.
