# Python, Go and Rust workspaces; polyglot repos

Load when the monorepo includes Python, Go, or Rust packages, or mixes languages under one task runner.

### Python — uv / Poetry workspaces

[`uv`](https://docs.astral.sh/uv/) is the modern default (fast, cross-platform, one tool; it supersedes Rye).

`pyproject.toml` at the root with `[tool.uv.workspace]`:
```toml
[tool.uv.workspace]
members = ["packages/*", "apps/*"]

[tool.uv.sources]
shared-utils = { workspace = true }
```

Each package has its own `pyproject.toml`; `uv sync` resolves across the workspace.

Pair with Turborepo or Nx (they are language-agnostic for task orchestration) if the repo is polyglot.

### Go — Go workspaces

```
go.work
├── go.work
└── services/
    ├── api/
    │   ├── go.mod
    │   └── ...
    └── worker/
        ├── go.mod
        └── ...
```

`go.work` lets multiple modules resolve together without publishing to a proxy. Good for monorepos where services share internal libraries.

### Rust — Cargo workspaces

`Cargo.toml` at root:
```toml
[workspace]
members = ["crates/*"]
resolver = "2"

[workspace.dependencies]
serde = { version = "1", features = ["derive"] }
tokio = { version = "1", features = ["full"] }
```

Sub-crates reference workspace deps with `serde = { workspace = true }`. Keeps versions in sync automatically.

### Polyglot — Turborepo / Nx over the top

Turborepo and Nx do not care about language — they orchestrate any script. For a JS + Python + Go monorepo, use one of them as the task runner and let each language use its native package manager underneath.

## Package boundaries per language

#### Python

- [`deptry`](https://github.com/fpgmaas/deptry) / [`import-linter`](https://import-linter.readthedocs.io/) — enforce layered architecture.
- `pyproject.toml` `packages` field defines public surface.

#### Go

- Package visibility enforced at language level (`internal/`).
- [`go-arch-lint`](https://github.com/fe3dback/go-arch-lint) for declarative rules.

#### Rust

- Language-level module visibility (`pub(crate)`, `pub(super)`).
- Crate-level API is already explicit via `Cargo.toml` exports.
