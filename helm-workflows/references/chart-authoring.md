# Chart authoring

Load when creating or changing a Helm chart: layout, Chart.yaml, values, schema, templates, subcharts and library charts.

## Contents

- Chart anatomy
- Chart.yaml and semver
- values.yaml and schema
- Templates (labels, Deployment, checksum, helpers)
- Subcharts and library charts

## Chart anatomy

```
mychart/
├── Chart.yaml              # metadata: name, version, appVersion, dependencies
├── values.yaml             # documented defaults — the public API of the chart
├── values.schema.json      # (optional) JSON Schema for validation
├── templates/
│   ├── _helpers.tpl        # named templates, label helpers
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── ingress.yaml
│   ├── hpa.yaml
│   ├── serviceaccount.yaml
│   ├── configmap.yaml
│   ├── pdb.yaml
│   ├── networkpolicy.yaml
│   ├── tests/
│   │   └── test-connection.yaml
│   └── NOTES.txt
├── charts/                 # subchart dependencies (vendored via `helm dep update`)
└── README.md
```

## `Chart.yaml` — version discipline

```yaml
apiVersion: v2                         # always v2 (Helm 3+)
name: api
description: The api service.
type: application                       # or 'library'
version: 1.7.2                          # chart version — bump on every change to templates/values
appVersion: "2025.04.18"                # the app being packaged; free-form, prefer pinned
kubeVersion: ">=1.28.0"                 # minimum supported K8s
home: https://github.com/example/api
sources: [https://github.com/example/api]
maintainers:
  - name: Platform Team
    email: platform@example.com

dependencies:                           # subcharts
  - name: postgresql
    version: 1.2.3                      # placeholder: pin the exact version you have reviewed
    repository: oci://registry.example.com/charts   # your mirror; see "Subchart sources" below
    condition: postgresql.enabled

annotations:
  artifacthub.io/changes: |
    - kind: fixed
      description: probe endpoints now match container port
```

### Semver for charts

- **Major**: backwards-incompatible value changes (renamed keys, removed features). Users must read release notes.
- **Minor**: new features, backwards-compatible value additions.
- **Patch**: template fixes, doc changes, defaults tweaks without schema change.

Breaking a key means: any user's existing `values.yaml` stops working. Rename carefully, document migrations in the release notes.

## `values.yaml` — the public API of your chart

`values.yaml` is the chart's public API. Think of it as a schema.

### Structure

```yaml
# values.yaml — documented defaults

image:
  registry: registry.example.com
  repository: api
  # Use immutable image digest in environment overlays; keep a sensible tag here.
  tag: "2025.04.18"
  pullPolicy: IfNotPresent
  pullSecrets: []

replicaCount: 3

service:
  type: ClusterIP
  port: 80
  targetPort: 8080

ingress:
  enabled: false
  className: nginx
  annotations: {}
  hosts: []
  tls: []

resources:
  requests:
    cpu: 100m
    memory: 256Mi
  limits:
    memory: 512Mi               # no CPU limit by default; see rationale in README

podDisruptionBudget:
  enabled: true
  minAvailable: 1

autoscaling:
  enabled: false
  minReplicas: 3
  maxReplicas: 10
  targetCPUUtilizationPercentage: 75

networkPolicy:
  enabled: true
  allow:
    - namespaceSelector: { matchLabels: { role: ingress } }

podSecurityContext:
  runAsNonRoot: true
  runAsUser: 10001
  fsGroup: 10001
  seccompProfile: { type: RuntimeDefault }
containerSecurityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: { drop: [ALL] }

probes:
  startup:
    httpGet: { path: /healthz/live, port: http }
    failureThreshold: 30
    periodSeconds: 5
  liveness:
    httpGet: { path: /healthz/live, port: http }
    periodSeconds: 10
    failureThreshold: 6
  readiness:
    httpGet: { path: /healthz/ready, port: http }
    periodSeconds: 5
    failureThreshold: 3

config:                          # app-level env-vars the user can override
  LOG_LEVEL: info
  OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector.observability.svc:4317

# Never defaults for secrets. Users provide via helm-secrets / External Secrets.
# secretRefs: []

# Subchart value overrides
postgresql:
  enabled: false
  auth:
    existingSecret: api-postgres-auth
```

### Rules

- **Every key is documented by a comment.** If a key has no doc, a user will misconfigure it.
- **Group related keys.** `image.*`, `resources.*`, `probes.*`.
- **Sensible defaults for dev; safe defaults for prod.** Secure by default: `runAsNonRoot: true`, `networkPolicy.enabled: true`.
- **No secrets in defaults.** Never.
- **`values.schema.json`** for type validation when the chart is published.

### `values.schema.json`

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "required": ["image"],
  "properties": {
    "image": {
      "type": "object",
      "required": ["repository"],
      "properties": {
        "repository": { "type": "string", "minLength": 1 },
        "tag":        { "type": "string" },
        "pullPolicy": { "type": "string", "enum": ["Always", "IfNotPresent", "Never"] }
      }
    },
    "replicaCount": { "type": "integer", "minimum": 0 }
  }
}
```

`helm install` fails early on schema violation. Fast feedback beats a broken deploy.

## Templates — the discipline

### Standard labels + selectors

Use the [Helm standard label set](https://helm.sh/docs/chart_best_practices/labels/):

```yaml
# templates/_helpers.tpl
{{- define "api.labels" -}}
helm.sh/chart: {{ include "api.chart" . }}
{{ include "api.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: {{ .Values.partOf | default "platform" }}
{{- end -}}

{{- define "api.selectorLabels" -}}
app.kubernetes.io/name: {{ include "api.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
```

**Selector labels must be immutable across upgrades.** If you change `app.kubernetes.io/instance` across upgrades, Helm cannot match existing Pods and an upgrade rewrites everything. Pin `selectorLabels` and add more labels to `labels`.

### Deployment template essentials

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "api.fullname" . }}
  labels: {{- include "api.labels" . | nindent 4 }}
spec:
  replicas: {{ .Values.replicaCount }}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 25%
      maxUnavailable: 0
  revisionHistoryLimit: 10
  selector:
    matchLabels: {{- include "api.selectorLabels" . | nindent 6 }}
  template:
    metadata:
      labels: {{- include "api.labels" . | nindent 8 }}
      annotations:
        checksum/config: {{ include (print $.Template.BasePath "/configmap.yaml") . | sha256sum }}
    spec:
      serviceAccountName: {{ include "api.serviceAccountName" . }}
      securityContext: {{- toYaml .Values.podSecurityContext | nindent 8 }}
      terminationGracePeriodSeconds: 30
      containers:
        - name: api
          image: "{{ .Values.image.registry }}/{{ .Values.image.repository }}:{{ .Values.image.tag | default .Chart.AppVersion }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          securityContext: {{- toYaml .Values.containerSecurityContext | nindent 12 }}
          ports:
            - name: http
              containerPort: {{ .Values.service.targetPort }}
          startupProbe: {{- toYaml .Values.probes.startup | nindent 12 }}
          livenessProbe: {{- toYaml .Values.probes.liveness | nindent 12 }}
          readinessProbe: {{- toYaml .Values.probes.readiness | nindent 12 }}
          resources: {{- toYaml .Values.resources | nindent 12 }}
          env:
            {{- range $k, $v := .Values.config }}
            - name: {{ $k }}
              value: {{ $v | quote }}
            {{- end }}
```

### The `checksum/config` trick

```
checksum/config: {{ include (print $.Template.BasePath "/configmap.yaml") . | sha256sum }}
```

Forces the Deployment to roll when the ConfigMap content changes. Without it, a `helm upgrade` that only changes config leaves pods running old config. Apply to every ConfigMap and Secret the Pod consumes.

### `helpers.tpl` hygiene

Name helpers with the chart name prefix (`api.name`, `api.fullname`). Prevents subchart collisions. Use `include` not `template` so Helm can pipe through `nindent`.

## Subcharts and dependencies

```yaml
# Chart.yaml
dependencies:
  - name: postgresql
    version: 1.2.3                      # placeholder: pin the exact version you have reviewed
    repository: oci://registry.example.com/charts
    condition: postgresql.enabled
    tags: [database]
    alias: pg                # optional rename
```

```bash
helm dependency update ./mychart          # fetches into ./charts/
helm dependency build ./mychart           # uses Chart.lock; reproducible
```

**Commit `Chart.lock`**. It pins dependency versions across machines / CI.

### Subchart sources

Public chart repositories can change terms or freeze. The Bitnami catalog did in 2025: versioned images and charts moved to a legacy archive that receives no updates, and maintained images moved to a paid offering (see [bitnami/charts#35164](https://github.com/bitnami/charts/issues/35164)). Before depending on any third-party chart, check its current maintenance status and mirror the chart (and its images) into a registry you control.

Override subchart values:

```yaml
# values.yaml (parent)
postgresql:
  enabled: true
  auth:
    existingSecret: api-pg-auth
  primary:
    persistence:
      size: 50Gi
```

### Use library charts for shared templating

If you have 20 internal services with near-identical `deployment.yaml`, extract a [library chart](https://helm.sh/docs/topics/library_charts/) (`type: library`). Reduces duplication; one fix rolls to every consumer.
