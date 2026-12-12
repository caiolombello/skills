# Build acceleration and image size

Load when builds are slow, caches are not hitting, multi-arch is needed, or the image is bigger than it should be.

## Contents

- Build acceleration (BuildKit, cache mounts, registry cache, multi-arch)
- Image optimization (size levers, inspecting)

## Build acceleration

### BuildKit — always on

BuildKit is the default builder in current Docker (23+); older engines need `DOCKER_BUILDKIT=1`.

```bash
docker buildx build ...
# or with a dedicated buildx driver
docker buildx create --use --name ci --driver docker-container
docker buildx build --platform linux/amd64,linux/arm64 ...
```

BuildKit enables:
- `--mount=type=cache,...` — per-layer persistent caches for package managers.
- `--mount=type=secret,id=X` — secrets available only during `RUN`, never in layers.
- `--mount=type=bind,...` — bind host files without copying into a layer.
- Parallel independent stages.
- Inline cache export (`--cache-to type=inline`).

### Cache patterns

**Package-manager caches** (no secret contamination risk):
```dockerfile
# apt
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y ...

# pip / uv
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

# npm / pnpm / yarn
RUN --mount=type=cache,target=/root/.npm \
    npm ci

# cargo
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/app/target \
    cargo build --release

# go
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    go build -ldflags="-s -w" -o /out/app ./cmd/app
```

### Registry cache for CI

```bash
docker buildx build \
  --cache-from type=registry,ref=<registry>/<repo>:buildcache \
  --cache-to   type=registry,ref=<registry>/<repo>:buildcache,mode=max \
  --tag <registry>/<repo>:<tag> \
  --push .
```

`mode=max` caches every layer of every stage; `mode=min` (default) caches only final-stage layers. For CI, prefer `max` — the slight registry cost pays for itself on repeated builds.

GitHub Actions can use its native cache backend for BuildKit. Set it up with the official Docker Buildx actions pinned to reviewed full commit SHAs; keep cache scope and trust boundaries appropriate to the repository. See the [CI publishing reference](github-actions.md).

### Multi-arch

```bash
docker buildx create --use --name multiarch --driver docker-container
docker buildx inspect --bootstrap
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  --tag <registry>/<repo>:<tag> \
  --push .
```

Cross-compile inside the Dockerfile when possible (`TARGETOS`, `TARGETARCH`, `BUILDPLATFORM`) — faster than QEMU emulation:
```dockerfile
FROM --platform=$BUILDPLATFORM golang:<version> AS builder
ARG TARGETOS TARGETARCH
RUN GOOS=$TARGETOS GOARCH=$TARGETARCH go build -o /out/app ./cmd/app
```

### Other wins

- Put `.dockerignore` in the repo; exclude `.git`, `node_modules`, `dist`, `target`, `*.log`, `.env`. Shrinks build context dramatically.
- Use `COPY --link` when available (BuildKit): copies are addressable and cache-stable.
- Use heredocs for multi-line RUN (avoids `\\` soup):
  ```dockerfile
  RUN <<EOF
  set -euo pipefail
  apt-get update
  apt-get install -y --no-install-recommends ca-certificates
  rm -rf /var/lib/apt/lists/*
  EOF
  ```

## Image optimization

### Size levers (by impact)

1. **Pick a smaller base.** Distroless → Wolfi → slim → full. 800 MB → 80 MB is typical.
2. **Multi-stage.** Drop build tools, test deps, source maps.
3. **Install nothing you do not use.** `--no-install-recommends`, `--no-dev`, `--production`, `--omit=dev`.
4. **Clean in the same layer as install.** `rm -rf /var/lib/apt/lists/*` must be in the same `RUN` as `apt-get install`, else the data is already in a layer.
5. **Strip binaries** when language supports it. Go: `-ldflags="-s -w"`. Rust: `strip = true` in Cargo.toml.
6. **Consolidate `RUN`s only when they share state**, not for aesthetic reasons. Unrelated `RUN`s should stay split for cache granularity.
7. **No `ADD http://...`.** Use `RUN curl` + checksum verify, or `ADD --checksum=...` (BuildKit).

### Inspecting

- `docker image ls` — final size.
- `dive <image>` — layer-by-layer breakdown, highlights waste.
- `docker history <image> --no-trunc` — quick layer audit.
- `docker buildx build --progress=plain` — full build output, useful to see which steps take what.
