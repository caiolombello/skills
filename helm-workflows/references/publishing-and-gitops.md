# Publishing charts and GitOps

Load when publishing a chart to an OCI registry, signing it, or wiring a release into ArgoCD.

## Publishing charts

Modern: OCI registries (GHCR, ECR, Harbor, Docker Hub).

```bash
helm package ./mychart --version 1.7.2
helm push mychart-1.7.2.tgz oci://ghcr.io/your-org/charts

# Sign with cosign
cosign sign --key cosign.key ghcr.io/your-org/charts/mychart:1.7.2

# Install from OCI
helm install api oci://ghcr.io/your-org/charts/mychart --version 1.7.2 \
  --namespace prod --wait --timeout 5m     # add --atomic (Helm 3) or --rollback-on-failure (Helm 4)
```

Rules:
- Pin versions. `latest` for charts is as unsafe as `latest` for images.
- Sign charts. Users verify signatures in CI or at install time.
- Include `README.md` with example values, upgrade notes, deprecation notices.

## ArgoCD Application example

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: api-prod
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/your-org/charts
    targetRevision: v1.7.2
    path: charts/api
    helm:
      valueFiles:
        - ../../environments/prod/values.yaml
      parameters:
        - name: image.tag
          value: "2025.04.18"
  destination:
    server: https://kubernetes.default.svc
    namespace: prod
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=false
      - ServerSideApply=true
```

Rules:
- `selfHeal: true` undoes out-of-band changes. Good for drift but painful during a live incident — know how to pause sync (`argocd app set api-prod --sync-policy none`).
- `prune: true` deletes resources no longer in the chart. Combined with a template refactor, this can delete production workloads. Diff first.
