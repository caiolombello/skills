# Build and CI performance

Load this when builds, tests, or CI pipelines are slow; the forgotten bottleneck is developer productivity.

## Common wins

- **Incremental builds.** Vite, esbuild, Turbopack for JS. `tsc --incremental`. `mvn` incremental.
- **Persistent caches in CI.** See [`github-actions-workflows`](../../github-actions-workflows) + [`gitlab-ci-workflows`](../../gitlab-ci-workflows) for cache patterns.
- **Parallel test runs.** Most test runners support `--parallel` / `--shard`.
- **Split test suites.** Unit in parallel, integration serial, e2e on merge only.
- **Path filters in CI.** Do not re-run the full suite on a README change.
- **Profile the build.** `turbo run build --summarize` (or `--profile`), `esbuild --metafile`, `webpack --profile`.
