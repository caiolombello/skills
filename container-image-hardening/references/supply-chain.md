# Supply chain: scan, SBOM, sign, provenance, patching

Load when adding or reviewing image scanning, SBOMs, signing, provenance, emergency patching, or admission policy.

## Contents

- Scan (Trivy, Grype)
- SBOM
- Signing (cosign)
- Provenance
- In-place patching (Copacetic)
- Admission controllers

## Supply chain security

### Scan — Trivy / Grype

**Trivy** (full-featured):
```bash
trivy image --severity HIGH,CRITICAL --exit-code 1 --ignore-unfixed <image>
trivy image --format sarif --output trivy.sarif <image>
trivy config .                        # scans Dockerfile for misconfig
trivy fs . --scanners vuln,secret,misconfig
```

Useful flags:
- `--ignore-unfixed` — only fail on CVEs with a fix available (actionable).
- `--exit-code 1` — fail the CI job.
- `--severity HIGH,CRITICAL` — start here; add MEDIUM once pipeline is clean.
- `--ignorefile .trivyignore` — suppress known-accepted CVEs (with justification in comments).

**Grype** (Anchore):
```bash
grype <image> --fail-on high --output sarif --file grype.sarif
```

Both scanners disagree sometimes; running both in CI catches more. Pick one as the blocker.

### SBOM — Syft / Trivy

```bash
# Syft
syft <image> -o spdx-json > sbom.spdx.json
syft <image> -o cyclonedx-json > sbom.cdx.json

# Trivy (equivalent)
trivy image --format cyclonedx --output sbom.cdx.json <image>
```

Store the SBOM alongside the image: either as a build artifact or as an OCI referrer (via `cosign attest` below).

### Signing — Cosign

Keyless signing (OIDC, best for CI):
```bash
# During CI, with Fulcio/Rekor
cosign sign --yes <registry>/<repo>@sha256:<digest>
```

`--yes` skips the confirmation prompt, which a non-interactive CI job needs. Cosign v3 changed some defaults (for example the bundle format); check `cosign sign --help` and the verification flags for the installed major before copying commands between pipelines.

Attach the SBOM as an attestation:
```bash
cosign attest --predicate sbom.cdx.json \
  --type cyclonedx \
  <registry>/<repo>@sha256:<digest>
```

Verify (in deploy pipeline / admission controller):
```bash
cosign verify <registry>/<repo>@sha256:<digest> \
  --certificate-identity "https://github.com/<org>/<repo>/.github/workflows/<wf>.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"

cosign verify-attestation <registry>/<repo>@sha256:<digest> \
  --type cyclonedx \
  --certificate-identity ... --certificate-oidc-issuer ...
```

Always sign by **digest**, never by tag. Tags are mutable.

### Provenance (SLSA)

BuildKit emits SLSA provenance automatically when you enable it:
```bash
docker buildx build \
  --provenance=mode=max \
  --sbom=true \
  --tag <registry>/<repo>:<tag> \
  --push .
```

`mode=max` includes source, environment, materials. `--sbom=true` attaches an SBOM attestation. These become OCI referrers of the image manifest.

### In-place patching — Copacetic (`copa`)

**Emergency option, not the default path.** When a new CVE drops and the fix is an OS package upgrade, `copa` can patch the existing image faster than a rebuild. Treat the result as a stopgap: it produces a new digest without the original SBOM, provenance, and signatures, so re-attest it (below) and rebuild from the pinned base as soon as the base image or source is updated.


```bash
# 1. Generate a vulnerability report
trivy image --pkg-types os --ignore-unfixed \
  --format json --output report.json \
  <registry>/<repo>:<tag>

# 2. Patch
copa patch -r report.json -i <registry>/<repo>:<tag> -t <tag>-patched

# 3. Scan the patched image
trivy image <registry>/<repo>:<tag>-patched

# 4. Re-sign (and re-attach SBOM/provenance); patching changes the digest
cosign sign --yes <registry>/<repo>@sha256:<patched-digest>
```

`copa` only patches OS-level packages (apt/apk/dnf). App-level deps (npm/pip/go modules) still need a rebuild.

### Admission controllers (deploy-side)

Common setups:
- **Kyverno** / **OPA Gatekeeper** — verify `cosign` signature before scheduling the pod.
- **Sigstore Policy Controller** — policies that check signatures + attestations.
- **ECR Enhanced Scanning** / registry-native policy — block pulls of unscanned / critical-CVE images.

Skill stays at the build side; deploy-side enforcement is a separate concern.
