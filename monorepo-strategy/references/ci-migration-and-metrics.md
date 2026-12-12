# Monorepo CI caching, migration from polyrepo, and metrics

Load when wiring affected-graph CI and cache restore, migrating several repos into one, or setting devex metrics for the monorepo.

## Contents

- Caching in CI
- Migrating from polyrepo
- Observability for a monorepo

## Caching in CI

Without a remote cache, monorepo CI is still slow. Setup:

### GitHub Actions

Resolve the `<40-char-commit-sha>` placeholders with `git ls-remote --tags https://github.com/<owner>/<repo>.git <tag>` (see [`github-actions-workflows`](../../github-actions-workflows)).

**Affected filters need history.** `--filter="...[origin/main]"` and `nx affected --base=origin/main` compare against a git ref; a shallow clone (the default for `actions/checkout`) does not contain it. Use `fetch-depth: 0` on checkout, or fetch the base ref explicitly.

```yaml
- uses: actions/checkout@<40-char-commit-sha>  # vX.Y.Z
  with:
    fetch-depth: 0
    persist-credentials: false
- uses: pnpm/action-setup@<40-char-commit-sha>  # vX.Y.Z   (pnpm before setup-node, or cache: pnpm fails)
- uses: actions/setup-node@<40-char-commit-sha>  # vX.Y.Z
  with:
    node-version-file: .nvmrc
    cache: pnpm

- name: Restore Turborepo cache
  uses: actions/cache@<40-char-commit-sha>  # vX.Y.Z
  with:
    path: .turbo
    key: turbo-${{ runner.os }}-${{ github.sha }}
    restore-keys: |
      turbo-${{ runner.os }}-

- name: Run affected tasks
  run: pnpm turbo run build test lint --filter="...[origin/main]"
```

Prefer Turborepo Remote Cache for real leverage — local runners share with CI.

### GitLab CI

Same shape with `cache:` blocks keyed by lockfile + workspace config. Affected filters need history here too: GitLab clones shallowly by default (and `gitlab-ci-workflows` suggests `GIT_DEPTH: "20"`), so set `GIT_DEPTH: "0"` (full clone) on the jobs that run the affected graph, or fetch the target branch explicitly. See [`gitlab-ci-workflows`](../../gitlab-ci-workflows).

## Migrating from polyrepo

Minimum viable migration steps:

1. **Single source repo** — merge repos with `git subtree` or `git-filter-repo` to preserve history.
2. **Choose a task runner** — Turborepo for small / medium, Nx for larger / JS-heavy, Bazel only for very large polyglot.
3. **Workspace layout** — `apps/`, `packages/`, `tools/`. Pick conventions and enforce.
4. **One package manager** — pnpm is a strong default over npm / yarn classic.
5. **Shared tsconfig / eslint / prettier** at root; packages extend.
6. **CODEOWNERS** + boundary lint rules.
7. **CI uses affected-graph + remote cache** from day one.
8. **ADR** documenting the decision and the cost model.

First PR to land after migration: add a new shared package exercised by at least two apps, to prove the wiring.

## Observability for a monorepo

Unusual but relevant:
- Track **build time per task per package** over time — regressions compound.
- Track **cache hit rate** — falling hit rate means someone broke a cache key.
- Track **PR CI time p50 / p95** — the core developer-productivity SLI.
- Alert on **"build takes > N minutes"** — something regressed.

See [`observability`](../../observability) for SLO patterns; same logic applies to devex.
