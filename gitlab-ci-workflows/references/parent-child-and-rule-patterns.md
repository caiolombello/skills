# Parent-child pipelines and rule patterns

Load when splitting a monorepo into per-service child pipelines, or when you need `rules:` patterns beyond the basics in `SKILL.md` (changes filters, default-branch-or-tag).

## Parent-child pipelines for monorepos

For a monorepo where each service has its own pipeline:

```yaml
# Parent .gitlab-ci.yml
workflow:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH

stages: [trigger]

api:
  stage: trigger
  trigger:
    include: services/api/.gitlab-ci.yml
    strategy: depend                 # fails parent if child fails
  rules:
    - changes:
        - services/api/**/*
        - ci/templates/**/*

web:
  stage: trigger
  trigger:
    include: services/web/.gitlab-ci.yml
    strategy: depend
  rules:
    - changes:
        - services/web/**/*
```

Child pipelines run in parallel; each service only builds when its files change.

For change detection across many packages and affected-graph tooling, see [`monorepo-strategy`](../../monorepo-strategy).

## Rule patterns

```yaml
# Run only on MRs that touch backend files
rules:
  - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    changes:
      - backend/**/*
      - Dockerfile
      - .gitlab-ci.yml
  - when: never

# Run on default branch OR tag
rules:
  - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  - if: $CI_COMMIT_TAG
```

`[skip ci]` / `[ci skip]` in a commit message is honored by GitLab natively; do not reimplement it in `rules:`.
