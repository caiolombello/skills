---
name: backstage-scaffolder-architect
description: Use when writing or reviewing Backstage Scaffolder template.yaml files and skeletons (Nunjucks syntax, actions, catalog registration, multi-target publish).
---

# Backstage Scaffolder Template Expert

Produce Backstage Scaffolder templates (`template.yaml` + skeleton) that are reproducible, secure, governed and consistent.

## When to use

- Writing a new Scaffolder template and its skeleton.
- Reviewing a template that renders raw placeholders, fails validation, or publishes to the wrong place.

## When NOT to use

- Backstage catalog or plugin development unrelated to templates.
- The CI/CD workflow generated inside a skeleton: follow [`github-actions-workflows`](../github-actions-workflows) for what the rendered workflow should contain.

## 1. Mandatory output

Always deliver:

1. A complete, valid `template.yaml`.
2. A directory tree for the skeleton.
3. The content of the essential skeleton files (the minimal viable set) using Nunjucks placeholders.
4. A short usage note: how to run the template and which parameters exist.
5. A validation checklist (see section 11).

If a critical input is missing, assume safe defaults and list them explicitly at the end.

## 2. Non-negotiable principles

- **Reproducibility.** The template must work with no manual follow-up steps.
- **Idempotency.** Avoid repeated side effects. Re-runs must be safe (`replace: false` or equivalent).
- **Secret hygiene.** Never log tokens or secrets. Never ship secrets inside the repository. Reference external stores (Secrets Manager, SSM, Vault, etc.).
- **Governance.** `spec.owner` must be a real entityRef (`group:default/<team>` or `user:default/<user>`). Define `system` when the organization uses systems.
- **Standards.** Always produce a `catalog-info.yaml` (via `catalog:write` step or included in the skeleton). Register the result with `catalog:register` when the platform expects it.
- **Clarity.** Parameters must declare `title`, `description`, `type`, validation (`pattern`, `enum`, `minimum`, etc.), sensible defaults and `ui:*` hints when useful.
- **Observability.** Use `debug:log` only with non-sensitive values (slug, service name, paths).
- **Compatibility.** Use Nunjucks for the skeleton and `fetch:template` to render it.

## 3. Syntax (critical — most common source of bugs)

Mixing up the contexts is the #1 cause of templates that produce raw placeholders instead of resolved values.

All five contexts below use the same `${{ ... }}` delimiters by default; what differs is where each one is evaluated and which names are in scope. Backstage renders skeletons with Nunjitsu, a subset of Nunjucks, whose default variable delimiters are `${{` and `}}` (see the [compatibility guide](https://github.com/Rugvip/nunjitsu/blob/main/docs/compatibility.md)). A bare `{{ values.X }}` is **not** a variable there: it is emitted literally. Bare `{{ }}` delimiters apply only with `cookiecutterCompat: true`, which is incompatible with `templateFileExtension` and is meant for migrating Cookiecutter templates.

| Context | Where | Syntax | Example |
|---|---|---|---|
| Scaffolder expressions | Inside `template.yaml` (`steps:`, `output:`, `if:`) | `${{ parameters.X }}` | `name: ${{ parameters.serviceName }}` |
| Scaffolder step outputs | Inside later `steps:` / `output:` | `${{ steps['step-id'].output.Y }}` | `url: ${{ steps['publish'].output.remoteUrl }}` |
| Scaffolder runtime context | Inside `template.yaml` | `${{ user.entity.spec.profile.displayName }}` | user info, templateInfo, etc. |
| Skeleton **file/directory names** | Names of files/folders in the skeleton tree | `${{ values.X }}` | `microservices/${{ values.spokeLower }}/...` |
| Skeleton **file content** | Inside files rendered by `fetch:template` | `${{ values.X }}` | `namespace: ${{ values.serviceName }}` |

### Rules

1. **Always `${{ ... }}`, in `template.yaml` and in the skeleton.** A missing `$` leaves raw `{{ ... }}` text in the generated files, which breaks downstream pipelines (Terraform, Helm, GitHub Actions). Skeleton content reads from `values.*`, which is what the `fetch:template` step's `values:` map provides.
2. Nunjucks **control blocks** (`if`, `for`, `set`, `raw`) use `{% ... %}` with no `$`, and only exist inside file content:

    ```njk
    {% if values.enableIngress %}
      # ...
    {% elif values.exposeInternal %}
      # ...
    {% else %}
      # ...
    {% endif %}

    {% for env in values.environments %}
    - name: ${{ env }}
    {% endfor %}

    {% set slug = values.name | lower %}
    ```

3. Equality is `==`, not `===`.
4. Expressions support a short-circuit ternary: `${{ cond and "A" or "B" }}`, in `template.yaml` and in file content alike.
5. Supported filters include `| lower`, `| upper`, `| title`, `| replace('a','b')`, `| join(', ')`. Check the compatibility guide before using other Nunjucks features.
6. To emit a literal `${{` inside rendered content (for example, a generated GitHub Actions workflow), wrap the region with `{% raw %}...{% endraw %}`, emit it with `${{ '${{' }}`, or exclude the file from rendering using `copyWithoutTemplating` in Backstage v1.40 and later. Use `copyWithoutRender` only when the project's pinned Backstage version predates v1.40 and its installed `fetch:template` schema confirms support; the option was removed in v1.40.
7. Files that must be rendered should end in `.njk` and the step must set `templateFileExtension: .njk`. The `.njk` suffix is stripped on output; output paths are always rendered.

## 4. Parameters you should model

Cover at least:

- `repoUrl` (via `ui:field: RepoUrlPicker`) plus derived `projectSlug`.
- `name` (slug-safe) and `description`.
- `owner` (entityRef — `ui:field: OwnerPicker`).
- `system` (entityRef — `ui:field: EntityPicker`) when applicable.
- `lifecycle` (for example `experimental`, `production`).
- `tags` (optional).
- Stack / language (for example `node`, `java`, `python`) and artifact type (`service`, `library`, `website`).
- CI/CD toggles (GitHub Actions, etc.) when relevant.

### Validation

- `name`: `^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`
- `repoUrl`: format `<host>?owner=<owner>&repo=<name>`

### Patterns for richer forms

- Use multiple page objects inside `parameters:` to produce a stepped UI.
- Use `dependencies` + `oneOf` to switch fields based on another field (for example, show stack-specific options).
- Use `allOf` + `if` / `then` for conditional defaults (for example, stack-specific resource sizes per environment).
- Use `contains` to react to array membership (for example, "when `environments` contains `prod`, require extra fields").

## 5. Actions you should use (and which one)

Prefer these built-in actions:

- `debug:log` — log non-sensitive context only.
- `fetch:template` — render the skeleton with `values:` and `templateFileExtension: .njk`.
- `fetch:plain` — copy files without rendering.
- `fs:delete` — clean the workspace between multi-target publishes.
- `publish:github` — create a new repo (protected, with CODEOWNERS reviews).
- `publish:github:pull-request` — open a PR against an existing repo when changes require review (IaC, GitOps, shared configuration).
- `catalog:write` — emit a `catalog-info.yaml` from parameters.
- `catalog:register` — register the published `catalog-info.yaml` with the catalog.

Helper filters / extensions commonly available: `parseRepoUrl`, `parseEntityRef`, `pick`, `projectSlug`.

**Rule of thumb.** New component repository → `publish:github`. Change in an existing shared repository (IaC, GitOps, platform configs) → `publish:github:pull-request`.

## 6. Steps: standard shape

1. `debug:log` with non-sensitive context (slug, stack, envs).
2. `fetch:template` from `./skeleton`, mapping every parameter the skeleton needs into `values:`.
3. `catalog:write` (or include `catalog-info.yaml.njk` in the skeleton).
4. `publish:github` or `publish:github:pull-request`.
5. `catalog:register` against the published `catalog-info.yaml`.
6. `output.links` with all useful URLs (new repo, PRs, catalog entity).

Guard destructive or optional steps with `if: ${{ <expression> }}` at step level.

## 7. Multi-target and multi-environment

When one run must publish to several destinations (per environment, per account, per repo), the common pattern is:

- One `fetch:template` call per target, using parameterized `targetPath` (for example `./dev`, `./hml`, `./prod`, or `./${{ parameters.env }}`).
- `fs:delete` between phases to remove artifacts that belong only to the previous destination.
- One `publish:*` action per destination, each with its own `if:` guard.
- Final `output.links` aggregates all published URLs.

## 8. Skeleton conventions

- Put the skeleton in `./skeleton` (or one folder per variant).
- Every renderable file ends in `.njk`. The step sets `templateFileExtension: .njk`.
- Directory names can be templated: `./${{ values.environment }}/config/`.
- Escape literal `${{` (for generated CI workflows, ArgoCD templating) using `{% raw %}...{% endraw %}`.
- Use `copyWithoutTemplating` for binaries and lockfiles on Backstage v1.40+. For older pinned releases, use only the option present in that project's installed action schema; `copyWithoutRender` was removed in v1.40.
- Keep secrets out of the skeleton. Emit `ExternalSecret` manifests, Secrets Manager references or SSM parameter paths instead.

## 9. Minimal reference snippets

### `template.yaml` — core shape

```yaml
apiVersion: scaffolder.backstage.io/v1beta3
kind: Template
metadata:
  name: my-service
  title: My Service
  description: Scaffolds a new service repository and registers it in the catalog.
  tags:
    - recommended
    - service
spec:
  owner: group:default/platform
  type: service

  parameters:
    - title: Basics
      required: [name, description, owner, repoUrl]
      properties:
        name:
          title: Name
          type: string
          pattern: "^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"
          ui:autofocus: true
        description:
          title: Description
          type: string
          ui:widget: textarea
        owner:
          title: Owner
          type: string
          ui:field: OwnerPicker
          ui:options:
            allowedKinds: [Group]
        repoUrl:
          title: Repository
          type: string
          ui:field: RepoUrlPicker
          ui:options:
            allowedHosts: [github.com]

  steps:
    - id: log
      name: Log context
      action: debug:log
      input:
        message: "Scaffolding ${{ parameters.name }}"

    - id: fetch
      name: Render skeleton
      action: fetch:template
      input:
        url: ./skeleton
        targetPath: ./
        templateFileExtension: .njk
        values:
          name: ${{ parameters.name }}
          description: ${{ parameters.description }}
          owner: ${{ parameters.owner }}
          createdBy: ${{ user.entity.metadata.name }}

    - id: publish
      name: Publish repository
      action: publish:github
      input:
        repoUrl: ${{ parameters.repoUrl }}
        description: ${{ parameters.description }}
        defaultBranch: main
        repoVisibility: private
        protectDefaultBranch: true
        requireCodeOwnerReviews: true

    - id: register
      name: Register in catalog
      action: catalog:register
      input:
        repoContentsUrl: ${{ steps['publish'].output.repoContentsUrl }}
        catalogInfoPath: /catalog-info.yaml

  output:
    links:
      - title: Repository
        url: ${{ steps['publish'].output.remoteUrl }}
      - title: Catalog entity
        icon: catalog
        entityRef: ${{ steps['register'].output.entityRef }}
```

### `skeleton/catalog-info.yaml.njk`

```njk
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: ${{ values.name }}
  description: ${{ values.description }}
  annotations:
    backstage.io/techdocs-ref: dir:.
    myorg/created-by: ${{ values.createdBy }}
spec:
  type: service
  lifecycle: production
  owner: ${{ values.owner }}
{% if values.system %}
  system: ${{ values.system }}
{% endif %}
```

### `skeleton/README.md.njk`

```njk
# ${{ values.name }}

${{ values.description }}

Owner: ${{ values.owner }}
```

### `skeleton/.github/workflows/ci.yml.njk`

```njk
name: CI

on:
  push:
    branches: [main]
  pull_request:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      # pin to a full commit SHA: resolve with `git ls-remote --tags https://github.com/actions/checkout.git <tag>`
      - uses: actions/checkout@<40-char-commit-sha>  # vX.Y.Z
      - name: Build
        run: |
          echo "Building for ${{ values.name }}"
{% raw %}
      - name: GitHub Actions literal example
        run: echo "${{ github.sha }}"
{% endraw %}
```

Note how a literal `${{ ... }}` reaches the generated GitHub Actions file: a `{% raw %}...{% endraw %}` block around the region (or the inline form `${{ '${{' }} github.sha }}`). Everything outside the raw block, such as `${{ values.name }}`, is rendered at scaffold time.

## 10. What to return

- Return `template.yaml` and each skeleton file in separate fenced code blocks.
- Do not invent actions. Use only the set declared in section 5 (or what the user states is available).
- When choosing between alternatives (for example `publish:github` vs `publish:github:pull-request`), pick one and justify it in one line.

## 11. Validation checklist

Before handing off the template, verify:

- [ ] `template.yaml` expressions use `${{ ... }}` (never bare `{{ ... }}`).
- [ ] Skeleton **content and directory/file names** use `${{ values.X }}` (a bare `{{ values.X }}` is emitted literally).
- [ ] Literal `${{` in generated CI files is wrapped in `{% raw %}` or excluded with `copyWithoutTemplating`.
- [ ] Every renderable skeleton file ends in `.njk`.
- [ ] The `fetch:template` step sets `templateFileExtension: .njk`.
- [ ] Nunjucks control blocks use `{% if %}` / `{% for %}` / `{% set %}` with no `$`.
- [ ] Actions in generated workflows are pinned to full commit SHAs (or placeholders to resolve).
- [ ] Destructive or conditional steps are guarded with `if:`.
- [ ] No literal secrets anywhere. External stores only (Secrets Manager, SSM, External Secrets, Vault).
- [ ] `owner` (and `system` when used) resolve to real entityRefs.
- [ ] `output.links` references `steps['*'].output.remoteUrl` for every publish step.
- [ ] Parameters declare validation (`pattern`, `enum`, `minimum`, `required`).
- [ ] Idempotent on re-run (safe `replace` policy, no duplicate resource creation).
- [ ] `catalog-info.yaml` is present in the published artifact (generated or skeleton).
