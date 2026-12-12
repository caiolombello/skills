# Runtime, init, health checks and reproducible builds

Load when the container needs an init process or signal handling, a `HEALTHCHECK`, reproducible/auditable builds, Pod-side hardening, or Dockerfile linting.

## Contents

- Runtime init and signal handling
- `HEALTHCHECK` directives
- Reproducible builds
- Runtime side (Kubernetes Pod spec)
- Linting with hadolint

## Runtime init and signal handling

Containers run the entrypoint as PID 1. PID 1 has two special responsibilities: reaping zombie children and receiving kernel signals. Many application runtimes fail at one or both.

### When to use `tini` / `dumb-init`

Add a minimal init when:

- The entrypoint spawns child processes and zombies can accumulate (common with Node, Python multiprocessing, shell-based wrappers).
- The entrypoint is a shell script — shells swallow or proxy signals unpredictably.
- The app does not install its own `SIGTERM` handler and you see containers hanging for the full termination grace period.

### Option A — use the distro's init

Distroless images do **not** ship an init. Install `tini` in the build stage and copy the binary in (Debian: `apt-get install tini` provides `/usr/bin/tini`; Alpine and Wolfi: `apk add tini`). Verify the copied binary runs on the final base with `docker run`.

```dockerfile
FROM python:<version>-slim-<release> AS builder      # same Debian release as the runtime image
RUN apt-get update && apt-get install -y --no-install-recommends tini \
 && rm -rf /var/lib/apt/lists/*

FROM gcr.io/distroless/python3-<release>:nonroot@sha256:<digest>
COPY --from=builder /usr/bin/tini /usr/bin/tini
# ... copy artifacts ...
ENTRYPOINT ["/usr/bin/tini", "--", "/app/.venv/bin/python", "-m", "src.main"]
```

### Option B — let Docker inject `tini`

`docker run --init ...` (and `containerd` with `--init` equivalent) wraps the container with `tini` without touching the image. Fine for local dev; not always available in production orchestrators.

### When **not** to use an init

- The app (Go, Rust, compiled binaries) already handles signals correctly and spawns no child processes. Extra process adds nothing.
- Using `s6-overlay` or any supervisor already — they do init duties.

## `HEALTHCHECK` directives

`HEALTHCHECK` is interpreted by Docker Engine, Compose, Swarm, Podman, and most registry UIs. Kubernetes ignores it and uses its own probes — but the directive still documents the app's health contract.

```dockerfile
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1
```

Rules:

- `--start-period` covers slow app startup; during it, failures don't count against `--retries`.
- Use `CMD` (exec form preferred). Never shell out to heavy commands; probe should be cheap.
- For distroless images without `curl`, use a language-native probe:
  ```dockerfile
  HEALTHCHECK CMD ["/app/.venv/bin/python", "-c", "import urllib.request,sys; sys.exit(0) if urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=3).status==200 else sys.exit(1)"]
  ```
- When the orchestrator is Kubernetes, define the probe in the Pod spec too — `HEALTHCHECK` is ignored there.

## Reproducible builds

Enable reproducibility when images need to be auditable or when SLSA requires bit-identical rebuilds:

- Pin **everything** by digest or lockfile: base image, OS packages (e.g., `apt-get install pkg=version`), language deps via lockfiles (`uv.lock`, `package-lock.json`, `Cargo.lock`, `go.sum`).
- Set `SOURCE_DATE_EPOCH` to a fixed value (usually the commit timestamp) so timestamps in layers are deterministic:
  ```bash
  export SOURCE_DATE_EPOCH=$(git log -1 --pretty=%ct)
  docker buildx build --build-arg SOURCE_DATE_EPOCH ...
  ```
- Use BuildKit's `--output type=image,rewrite-timestamp=true` (available in recent buildx) to rewrite layer mtimes.
- Avoid `RUN` steps that embed entropy (random ids, temp filenames with `$$`).

Reproducibility is a spectrum. Bit-for-bit is hard; byte-equivalent content where it matters is achievable and usually enough.

## Security hardening — runtime side (k8s Pod spec)

The image is one half of the story. When deploying, pair with:

```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 65532          # matches distroless :nonroot
  readOnlyRootFilesystem: true
  allowPrivilegeEscalation: false
  capabilities:
    drop: ["ALL"]
  seccompProfile:
    type: RuntimeDefault
volumes:
  - name: tmp
    emptyDir: {}
volumeMounts:
  - name: tmp
    mountPath: /tmp
```

`readOnlyRootFilesystem: true` combined with `tmpfs` mounts for `/tmp` and any app write paths catches a surprising amount of runtime drift and limits exploit blast radius. If the app cannot run on a read-only rootfs, that is itself a finding worth tracking.

## Linting — `hadolint`

Adds static checks specifically for Dockerfiles that Trivy's config scan doesn't cover.

```bash
hadolint Dockerfile
hadolint --ignore DL3008 Dockerfile     # ignore "pin apt versions" when base is Wolfi/chainguard
hadolint --failure-threshold error Dockerfile
```

Run `hadolint Dockerfile` alongside `trivy config` in CI. If wrapping Hadolint in a GitHub Action, pin that action to a reviewed full commit SHA and scope its permissions to the lint job.
