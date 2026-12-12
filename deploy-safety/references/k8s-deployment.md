# Kubernetes Deployment essentials for safe rollouts

Load this when writing or reviewing a raw Deployment manifest for zero-downtime rolling updates. For chart-based deployments see [`helm-workflows`](../../helm-workflows).


```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
  namespace: prod
  annotations:
    kubernetes.io/change-cause: "v1.42.0 — PR #847"   # populates `rollout history`
spec:
  replicas: 6
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 25%
      maxUnavailable: 0     # zero-downtime: never drop below target
  revisionHistoryLimit: 10    # enables rollback
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
        version: v1.42.0
    spec:
      terminationGracePeriodSeconds: 30
      containers:
        - name: api
          image: registry.example.com/api@sha256:...   # digest, not tag
          readinessProbe:
            httpGet: { path: /healthz/ready, port: 8080 }
            initialDelaySeconds: 5
            periodSeconds: 5
            failureThreshold: 3
          livenessProbe:
            httpGet: { path: /healthz/live, port: 8080 }
            initialDelaySeconds: 30
            periodSeconds: 10
            failureThreshold: 6
          startupProbe:
            httpGet: { path: /healthz/live, port: 8080 }
            failureThreshold: 30
            periodSeconds: 5
          lifecycle:
            preStop:
              httpGet: { path: /internal/drain, port: 8080, scheme: HTTP } # app must implement this handler
          resources:
            requests: { cpu: 100m, memory: 256Mi }
            limits:   { memory: 512Mi }                           # no CPU limit by default
```

Key rules:
- **`maxUnavailable: 0`** for a truly zero-downtime rolling deploy. `25%` is the default but is not zero-downtime.
- **`readinessProbe` gates traffic**, not `livenessProbe`. Wrong probe config is the #1 cause of fake "successful" deploys that immediately error.
- **`livenessProbe` restarts the pod** when it is truly stuck. Make it lenient; tight liveness checks cause restart storms.
- **`startupProbe`** for slow-starting apps — do not abuse `initialDelaySeconds` on liveness.
- **`preStop` + `terminationGracePeriodSeconds`** — use an application-native drain endpoint or another handler supported by the exact image/runtime. An `exec` handler runs inside the container and requires the executable to exist; `/bin/sh -c sleep ...` fails in shell-less distroless images. The sample HTTP endpoint must idempotently stop readiness/traffic and wait for the app's drain condition before returning. Ensure the grace period covers endpoint propagation, hook time, and application shutdown; test the behavior with the selected image and Kubernetes version.
- **Pin the image by digest** (`@sha256:...`), not tag. Tags are mutable; digests are not.
- **`PodDisruptionBudget`** for any workload that must stay available during cluster operations.
- **`revisionHistoryLimit`** > 0 so `kubectl rollout undo` works.
