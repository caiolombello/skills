# Dockerfile details, labels and anti-patterns

Load when writing the metadata part of a Dockerfile (OCI labels, annotations, `STOPSIGNAL`, `HEALTHCHECK`), or when reviewing a Dockerfile against the anti-pattern list.

## Contents

- Rules embedded in the reference Dockerfile
- Labels, `STOPSIGNAL` and `HEALTHCHECK` block
- OCI labels and annotations
- Anti-patterns

## Rules embedded in the reference Dockerfile

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0) if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).status==200 else sys.exit(1)"]

EXPOSE 8000

ENTRYPOINT ["python", "-m", "src.main"]
```

Rules embedded in that structure:

- `# syntax=docker/dockerfile:1` at top enables cache mounts, secret mounts, heredocs.
- `FROM ... @sha256:<digest>` pins exactly.
- `WORKDIR` explicit; never rely on `/` or CWD of base image.
- `RUN --mount=type=cache,...` keeps apt/pip/npm caches across builds without baking them into the layer.
- Deps copied **before** source (cache survives source edits).
- `&& rm -rf /var/lib/apt/lists/*` and `--no-install-recommends` keep layer small when apt is used.
- Multi-stage: build deps never reach runtime.
- `ARG VERSION/REVISION/BUILD_DATE` + `LABEL org.opencontainers.image.*` put provenance on the image, queryable via `docker inspect` and most registries.
- `COPY --chown=<user>:<group>` when switching `USER` later, so files are readable by the runtime user without `RUN chown` (which would add a layer and duplicate the copied bytes).
- `ENV` set in the final stage only with runtime-needed vars; no secrets.
- `USER nonroot` (or explicit numeric uid) before `ENTRYPOINT`.
- `STOPSIGNAL` explicit when the app's default signal is not `SIGTERM` (nginx wants `SIGQUIT`, some JVMs want `SIGINT`).
- `HEALTHCHECK` declared even when the orchestrator (k8s, ECS) overrides it — it documents intent and Docker Compose / Swarm consume it directly.
- `ENTRYPOINT` as JSON array (exec form), so signals propagate correctly.
- No `CMD` with shell form if `ENTRYPOINT` handles it.

## Labels, `STOPSIGNAL` and `HEALTHCHECK` block

Add to the runtime stage of the reference Dockerfile in `SKILL.md`:

```dockerfile
# Build args for labels (passed from CI: --build-arg VERSION=... etc.)
ARG VERSION=dev
ARG REVISION=unknown
ARG BUILD_DATE

# OCI image labels: single source of truth for provenance
LABEL org.opencontainers.image.title="my-service" \
      org.opencontainers.image.description="What this service does in one line." \
      org.opencontainers.image.source="https://github.com/<org>/<repo>" \
      org.opencontainers.image.url="https://github.com/<org>/<repo>" \
      org.opencontainers.image.documentation="https://github.com/<org>/<repo>/blob/main/README.md" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.vendor="<org>" \
      org.opencontainers.image.licenses="Apache-2.0"

# Graceful shutdown signal; default is SIGTERM, set explicitly when the app expects something else.
STOPSIGNAL SIGTERM

# Read by Docker Engine, Compose, Swarm and Podman; Kubernetes ignores it and uses Pod probes.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/app/.venv/bin/python", "-c", "import urllib.request,sys; sys.exit(0) if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).status==200 else sys.exit(1)"]

EXPOSE 8000
```

## OCI labels and annotations

Two places metadata can live on an image:

- **Labels** (`LABEL` in Dockerfile) — stored in the image *config* blob. Travel with `docker pull` / `docker save`. Visible via `docker inspect`.
- **Annotations** — stored in the image *manifest* (or *index* for multi-arch). Registry-facing metadata (e.g., for UIs, policy engines). Set via `buildx` `--annotation`.

Both use the `org.opencontainers.image.*` namespace. Prefer labels for anything a running container or a pulled image should carry; prefer annotations for registry-facing metadata that does not need to roundtrip through `docker save`.

### Canonical label set

| Label | Meaning | Example |
|---|---|---|
| `org.opencontainers.image.title` | Short human-readable name | `api-gateway` |
| `org.opencontainers.image.description` | One-line purpose | `Edge HTTP gateway for the X platform` |
| `org.opencontainers.image.source` | Source repo URL | `https://github.com/org/repo` |
| `org.opencontainers.image.url` | Project homepage | `https://github.com/org/repo` |
| `org.opencontainers.image.documentation` | Docs URL | `https://.../README.md` |
| `org.opencontainers.image.version` | Version (semver / tag / sha) | `1.4.2` |
| `org.opencontainers.image.revision` | Commit SHA | `abc123...` |
| `org.opencontainers.image.created` | RFC 3339 build timestamp | `2024-05-09T22:30:00Z` |
| `org.opencontainers.image.vendor` | Organization | `my-org` |
| `org.opencontainers.image.licenses` | SPDX license expression | `Apache-2.0` or `Apache-2.0 OR MIT` |
| `org.opencontainers.image.authors` | Maintainers | `team@example.com` |
| `org.opencontainers.image.ref.name` | Tag / ref name | `main` |
| `org.opencontainers.image.base.name` | Base image tag used | `gcr.io/distroless/python3-debian13:nonroot` |
| `org.opencontainers.image.base.digest` | Base image digest used | `sha256:...` |

GitHub's `docker/metadata-action` can emit most of these labels when given the image name, source ref, and release metadata. If using it in a workflow, pin it to a reviewed full commit SHA; see [the CI publishing reference](github-actions.md) and [`github-actions-workflows`](../../github-actions-workflows).

Then pass `labels: ${{ steps.meta.outputs.labels }}` to `docker/build-push-action`.

### Organization-specific labels

Add your own under a namespace you own. Common pattern: `<domain>.<field>`. Examples:

```dockerfile
LABEL com.example.team="platform" \
      com.example.env="production" \
      com.example.cost-center="<value>" \
      com.example.pii="none"
```

Treat these the same way you'd treat Kubernetes labels — pick a small, stable set; avoid ad-hoc labels per image. Keep values short; `docker inspect` output bloats quickly.

### Annotations (buildx)

```bash
docker buildx build \
  --annotation "index:org.opencontainers.image.source=https://github.com/org/repo" \
  --annotation "manifest:org.opencontainers.image.title=api" \
  --tag <registry>/<repo>:<tag> \
  --push .
```

Prefixes: `manifest:`, `manifest-descriptor:`, `index:`, `index-descriptor:`. Use `manifest:` for per-arch manifests (most common case) and `index:` for the multi-arch index.

## Anti-patterns

- `FROM ubuntu` or `FROM image:latest` in production.
- `RUN apt-get install ...` without `--no-install-recommends`.
- `apt-get update` in a separate `RUN` from `apt-get install` (a cached layer serves a stale package index on later runs).
- `ADD` when `COPY` would do. `ADD` has implicit behaviors (url fetch, tar extract) that are easy to abuse.
- Repeated `ENV PATH=/something:$PATH` in many places: hard to reason about the final `PATH`. (`ENV` is image metadata, not a filesystem layer.)
- Running as root "for convenience", then `USER` is forgotten.
- `docker build .` with a 500 MB context because `.git` and `node_modules` are not in `.dockerignore`.
- Copying the entire repo with `COPY . .` before installing deps: cache-killer.
- Hardcoded `chmod 777`.
- Relying on binding ports below 1024 as non-root. It depends on the runtime's `net.ipv4.ip_unprivileged_port_start` default and capabilities; prefer a port >= 1024 and map it at the Service or `-p`.
- Baking env-specific config (`ENV STAGE=prod`) into the image; pass at runtime.
- Using `latest` for the scanner image (`trivy:latest`) and skipping db updates: pin the scanner too.
- Omitting `HEALTHCHECK` in images destined for Compose / Swarm / Podman.
- Dropping OCI labels and then wondering which commit a registry image came from: `org.opencontainers.image.revision` is free provenance.
- Shell-form `ENTRYPOINT` (`ENTRYPOINT python app.py`): the app runs under `/bin/sh -c`, signals do not reach it, and containers get stuck on shutdown.
- Running as non-root in the image but deploying with `runAsUser: 0` in the Pod: the image discipline is wasted.
