---
name: container-image-hardening
description: Use when writing or reviewing Dockerfiles/Containerfiles, image build CI, base-image choice, multi-stage/non-root builds, SBOM/signing, or shrinking/CVE-patching images.
---
# container-image-hardening

One skill for the four things that usually come together in container work: **correctness, security, build speed, image size**. Use as a checklist when producing or reviewing a Dockerfile and its build pipeline.

## Non-negotiables

1. **Never build `FROM` a floating tag in production** (`latest`, `alpine`, `22-bullseye`). Pin to a digest (`image@sha256:...`) or at minimum a fully-qualified tag (`python:<x.y.z>-slim-<release>`). Resolve digests yourself (`docker buildx imagetools inspect <image:tag>`); never paste one you did not resolve.
2. **Never ship as root.** Final image runs as a non-root user with `USER <uid>`.
3. **Never embed secrets at build time** via `ARG`, `ENV`, or `COPY`. Use BuildKit secret mounts (`--mount=type=secret`).
4. **Never invalidate the cache for no reason.** Order layers from least-to-most-volatile (dependencies before source).
5. **Multi-stage builds are default**, not an optimization. Final stage contains only runtime artifacts.
6. **Never publish an unscanned image.** Trivy or Grype scan runs in CI, with a fail-gate policy for HIGH/CRITICAL.
7. **Never merge a Dockerfile change without a working `docker build`.** No "looks right to me" reviews on image work.
8. **SBOM and signatures ship together.** If the image goes to a registry, attach the SBOM attestation and cosign signature.
9. **Rebuild from the pinned base and source to fix CVEs.** In-place patching with Copacetic is an emergency option for OS packages only (new digest, attestations lost); rebuild afterwards. See [references/supply-chain.md](references/supply-chain.md).

## Base image choice

Decide in this order:

1. **Distroless** (`gcr.io/distroless/*`) — no shell, no package manager, tiny attack surface. Use when the runtime does not need a shell (compiled binaries, JVM apps, Python/Node with a matching build stage).
2. **Chainguard / Wolfi** (`cgr.dev/chainguard/*`) — minimal, glibc-compatible, frequent CVE patches, signed + SBOMs attached. The free tier has historically exposed `latest` only, which conflicts with rule 1 unless you pin by digest; check current terms.
3. **`-slim` variants** (`python:<x.y.z>-slim-<release>`, `node:<x.y.z>-<release>-slim`) — small Debian, has a shell, has apt. Compromise between distroless and full.
4. **Full distro** (`debian`, `ubuntu`, `fedora`, each with a pinned release tag) — only when you need a package manager at runtime.
5. **Alpine** — only if your runtime is known to behave on musl. Python, Node, Ruby wheels/binaries often break; Go, Rust static binaries are fine.

Avoid `FROM ubuntu` with no tag, a 1.2 GB image where a distroless final stage would be 80 MB, and Alpine with glibc shims layered on (if you need glibc, switch base).

## Dockerfile structure (reference)

Python on distroless. The venv is **not relocatable**, so the build stage must match the runtime on three points: the same Debian release and Python minor, the same interpreter path, and the same venv path. Distroless Python lives at `/usr/bin/python`; the `python:` image uses `/usr/local/bin/python`, so symlink it in the build stage (this follows the official distroless guidance for Python). Check which Python and Debian release your distroless tag ships, and pick the matching `python:<minor>-slim-<release>`.

```dockerfile
# syntax=docker/dockerfile:1

# ---------- Stage 1: build ----------
# Python minor and Debian release must match the distroless tag below.
FROM python:<minor>-slim-<release>@sha256:<digest> AS builder

# Distroless interpreter path, so venv shebangs and symlinks stay valid at runtime.
RUN ln -s /usr/local/bin/python /usr/bin/python \
 && /usr/bin/python -m venv /app/.venv

# Dependency manifest first: maximises cache reuse.
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    /app/.venv/bin/pip install -r requirements.txt

# ---------- Stage 2: runtime ----------
FROM gcr.io/distroless/python3-<release>:nonroot@sha256:<digest> AS runtime

WORKDIR /app
# Same path as in the builder (/app/.venv); ownership matches the nonroot user (uid 65532).
COPY --from=builder --chown=nonroot:nonroot /app/.venv /app/.venv
COPY --chown=nonroot:nonroot src/ ./src/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER nonroot
ENTRYPOINT ["/app/.venv/bin/python", "-m", "src.main"]
```

The `-<release>` pair (for example `trixie` / `debian13`) moves over time; resolve the current one from the distroless README. If you use `uv` or another installer, confirm `readlink /app/.venv/bin/python` resolves to the runtime interpreter path before shipping. Resolve digests with `docker buildx imagetools inspect <image:tag>`.

Rules: pin `FROM` by digest, set `WORKDIR`, copy dependency manifests before source, keep build tools out of the final stage, set `USER`, and use exec-form `ENTRYPOINT`. The full rule list, OCI labels, `STOPSIGNAL`, `HEALTHCHECK` and the anti-pattern list are in [references/dockerfile-and-labels.md](references/dockerfile-and-labels.md).

## Secrets during build

Never:
```dockerfile
ARG NPM_TOKEN
RUN npm install
```
(Token lands in the build history.)

Do:
```dockerfile
RUN --mount=type=secret,id=npmrc,target=/root/.npmrc \
    npm ci
```
And invoke:
```bash
docker buildx build --secret id=npmrc,src="$HOME/.npmrc" ...
```
The secret is visible during the `RUN` and is never written to a layer.

For SSH-backed deps:
```dockerfile
RUN --mount=type=ssh git clone git@github.com:org/private.git
```
```bash
docker buildx build --ssh default ...
```

See the `pass-cli-secrets` skill for handling the host-side secret before it reaches buildx.

## Which reference to load

| Situation | Read |
|-----------|------|
| Adding OCI labels/annotations, `STOPSIGNAL`, `HEALTHCHECK`, reviewing for anti-patterns | [references/dockerfile-and-labels.md](references/dockerfile-and-labels.md) |
| PID 1 / zombies / signals, `tini`, reproducible builds, Pod `securityContext`, `hadolint` | [references/runtime-and-reproducibility.md](references/runtime-and-reproducibility.md) |
| Slow builds, cache mounts, registry cache, multi-arch, oversized images | [references/build-acceleration-and-size.md](references/build-acceleration-and-size.md) |
| Trivy/Grype, SBOM, cosign, SLSA provenance, Copacetic, admission policy | [references/supply-chain.md](references/supply-chain.md) |
| GitHub Actions publish/sign job boundaries | [references/github-actions.md](references/github-actions.md) |

## CI image publishing and signing

External actions in privileged jobs must be pinned to reviewed full commit SHAs; never copy a mutable tag or branch into a job with package-write or OIDC signing permissions. Keep build/test permissions separate from publish/sign permissions: grant `packages: write` only to the job that publishes and `id-token: write` only to the job that performs keyless signing. Workflow structure and SHA pinning live in [`github-actions-workflows`](../github-actions-workflows); the job-boundary recipe is in [references/github-actions.md](references/github-actions.md).

## Interaction with other skills

- [`github-actions-workflows`](../github-actions-workflows) / [`gitlab-ci-workflows`](../gitlab-ci-workflows) — CI structure for the build/scan/sign jobs.
- [`helm-workflows`](../helm-workflows) — deploys the image; references it by digest.
- [`pass-cli-secrets`](../pass-cli-secrets) — host-side secrets before they reach `buildx --secret`.
- [`security-hardening`](../security-hardening) — application-level security.

## Pre-flight checklist

Before pushing / publishing an image:

- [ ] Base image pinned by digest; digests resolved, not guessed.
- [ ] Multi-stage build; final stage has no compilers / build tools / test deps; build and runtime interpreters match (path and version) when a venv is copied.
- [ ] Final `USER` is non-root; files owned via `COPY --chown`.
- [ ] OCI labels present (at minimum `title`, `description`, `source`, `revision`, `version`, `created`, `licenses`); `HEALTHCHECK`/`STOPSIGNAL` set when the runtime reads them.
- [ ] `ENTRYPOINT` in exec form; init (`tini`) present if the app needs PID-1 help.
- [ ] No secrets in `docker history <image>`; `.dockerignore` excludes `.git`, vendor dirs, build artifacts, `.env*`.
- [ ] `docker build` runs cleanly in a fresh clone; `hadolint` and `trivy config .` pass.
- [ ] Trivy (or Grype) scan passes the chosen threshold (HIGH/CRITICAL, fixed only).
- [ ] SBOM, cosign signature, and provenance attached to the digest; downstream manifests reference the digest, not the tag.
- [ ] Deploy manifests set `runAsNonRoot`, `readOnlyRootFilesystem`, `capabilities.drop: [ALL]`.
