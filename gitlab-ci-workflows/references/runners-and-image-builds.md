# Runners, image builds, performance and cost

Load when choosing or configuring runners, building container images in GitLab CI without privileged Docker-in-Docker, or tuning pipeline speed and cost.

## Contents

- Runner discipline
- Building images without privileged DinD
- Performance
- Cost control

## Runner discipline

- **SaaS shared runners** for OSS and simple cases — cheap, autoscaling, no ops.
- **Self-hosted Kubernetes executor** for enterprise and scale — private networks, cost control, custom images.
- **Never run privileged containers** unless required for Docker-in-Docker. Prefer Buildah or BuildKit rootless (see below).
- **Tag runners** and pin jobs to tags: `tags: [k8s, linux]`. Prevents accidental scheduling on a mismatched runner.
- **Resource limits** in runner config — per-job CPU / memory caps.

## Building images without privileged DinD

Docker-in-Docker needs `privileged: true`, a significant security concern. Kaniko used to be the default answer, but **`GoogleContainerTools/kaniko` was archived in June 2025 and gets no fixes**; GitLab's own docs say the original project is no longer maintained. A community fork exists (`osscontainertools/kaniko`) that GitLab explicitly does not support or endorse. Do not start new pipelines on the archived image.

| Option | Notes |
|--------|-------|
| BuildKit rootless (`moby/buildkit:rootless`, `buildctl-daemonless.sh build --frontend dockerfile.v0 ...`) | Maintained. Needs user namespaces on the runner; see BuildKit's `docs/rootless.md` for the seccomp/AppArmor/`--oci-worker-no-process-sandbox` trade-offs. |
| Buildah / Podman | Maintained, daemonless; rootless setup depends on the runner (storage driver, user namespaces). |
| Community kaniko fork | Only with an explicit risk decision; pin by digest and track its status. |
| DinD on isolated, ephemeral, single-tenant runners | Last resort when the above cannot run; treat the runner as compromised-by-design. |

Whatever you choose: authenticate to the registry with the job token or an OIDC-derived credential, record the pushed digest as an artifact, and pin the builder image by digest (resolve it yourself, for example with `docker buildx imagetools inspect <image:tag>`). Verify the runner prerequisites with a trial build before standardizing. Broader image discipline (signing, SBOM, distroless): [`container-image-hardening`](../../container-image-hardening).

## Performance

- **Use `needs:`** — parallelize aggressively.
- **Cache lockfile-hashed.**
- **`GIT_DEPTH` small** — shallow clone unless you need history.
- **`GIT_STRATEGY: fetch`** — reuse working dir.
- **Interruptible jobs** — cancel stale MR runs.
- **Child pipelines** for monorepo.
- **Self-hosted runners with warm caches** for tight feedback.
- **Profile** job durations in the pipeline details view and CI/CD analytics; find the long-tail jobs.

## Cost control

- Pin `timeout:` so a runaway job doesn't consume all minutes.
- Use `interruptible: true` + MR pipeline rules to prevent duplicate branch+MR pipelines.
- Review `Minutes usage` monthly: Group / Project Settings → Billing.
- Archive job logs older than N months; don't keep artifacts longer than needed.

For caching, concurrency and matrix concepts shared with GitHub, see [`github-actions-workflows`](../../github-actions-workflows).
