# Versioning and release in a monorepo

Load when choosing fixed vs independent versioning, setting up Changesets, Nx Release, or Release Please, or fixing release automation.

## Versioning and release

Two main strategies:

### Fixed versioning

All packages share one version (in Lerna, a single `"version"` in `lerna.json`; the alternative is `"version": "independent"`). Every release bumps everyone. Simple but wasteful — a patch to `@acme/utils` forces `@acme/api` to bump.

### Independent versioning (recommended)

Each package has its own version. Bump only what changed.

- **Changesets** (`@changesets/cli`) — the modern default for JS/TS. Each PR includes a `.changeset/*.md` declaring bump type and summary. On release, all pending changesets are consumed into a version bump + CHANGELOG.
- **Nx Release** — Nx's built-in orchestrator.
- **Release Please** — Google's automation; cross-language.

Workflow (Changesets example):
1. PR author runs `pnpm changeset` → creates a markdown file with bump type + notes.
2. PR lands with the changeset file.
3. "Release" PR is auto-generated when changesets accumulate, bumping versions and consolidating CHANGELOGs.
4. Merging the Release PR publishes to the registry and tags.
