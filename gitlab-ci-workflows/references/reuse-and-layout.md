# Pipeline layout and reuse (include, extends, components)

Load when organizing `.gitlab-ci.yml` into several files, sharing job templates, pulling templates from another project, or building CI/CD components with `spec:inputs`.

## Contents

- File layout
- `include:` templates and `extends:`
- CI/CD components and `spec:inputs`

## File layout

```
.gitlab-ci.yml                      # entry point — usually thin; delegates via include
ci/
├── templates/
│   ├── build.yml                   # reusable job definitions
│   ├── test.yml
│   ├── security.yml
│   └── deploy.yml
├── rules/
│   └── common.yml                  # shared rule fragments
└── scripts/
    └── ensure-clean.sh
```

Entry point example:

```yaml
# .gitlab-ci.yml
include:
  - local: 'ci/templates/build.yml'
  - local: 'ci/templates/test.yml'
  - local: 'ci/templates/security.yml'
  - local: 'ci/templates/deploy.yml'

stages: [build, test, scan, deploy]

default:
  image: node:<x.y.z>-bookworm-slim@sha256:<digest>
  interruptible: true                # allow newer pipelines to cancel this one
  timeout: 30m
  retry:
    max: 2
    when:
      - runner_system_failure
      - stuck_or_timeout_failure
```

## `include:` templates — DRY pipelines

```yaml
# ci/templates/test.yml
.test-template:
  image: node:<x.y.z>-bookworm-slim@sha256:<digest>
  cache:
    key:
      files: [pnpm-lock.yaml]
    paths: [.pnpm-store/]
    policy: pull-push                 # optional download cache only
  before_script:
    - corepack enable
    - pnpm config set store-dir .pnpm-store
    - pnpm install --frozen-lockfile

unit-test:
  extends: .test-template
  stage: test
  script:
    - pnpm test

integration-test:
  extends: .test-template
  stage: test
  services:
    - name: postgres:16-alpine@sha256:<digest>
      alias: postgres
  variables:
    POSTGRES_PASSWORD: pgpass
  script:
    - pnpm test:integration
```

Use `extends:` for inheritance. Use `!reference [.template, key]` to pick up specific fragments. Use `include:` to pull templates from other repos (lock by Git ref, not `master`).

```yaml
include:
  - project: 'platform/ci-templates'
    ref: v2.14.0                     # never @master
    file: '/templates/node.yml'
```

Pin `ref:` to a tag or commit SHA — same rule as pinning third-party actions on GitHub.

### CI/CD components and `spec:inputs`

For parameterized reuse across projects, GitLab's current mechanism is the CI/CD component with typed inputs. `include:` and `extends:` remain valid for plain sharing.

```yaml
# templates/build.yml in the component project
spec:
  inputs:
    job-stage:
      default: build
---
build:
  stage: $[[ inputs.job-stage ]]
  script: ./build.sh
```

```yaml
# consumer
include:
  - component: $CI_SERVER_FQDN/<group>/<project>/<component>@<version>   # pin a release tag or SHA
    inputs:
      job-stage: build
```

Inputs are specified separately for each `include:` entry. Pin the component `@<version>` as strictly as a template `ref:`.
