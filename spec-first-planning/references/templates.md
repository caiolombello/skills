# Spec, plan, and task templates

Load this when writing the spec, the approach document, or the task list, or when you need the worked example of a task breakdown.

## Contents

- Spec (7 sections)
- Approach document
- Task template
- Worked example

## Spec (7 sections)

A good spec is short and scannable — not a novel. Target 1-2 pages.

```markdown
# Spec: <Feature / Project Name>

## 1. Objective
<What we are building and why. Who is the user. What success looks like.
 Acceptance criteria from the user's POV.>

## 2. Scope
### In scope
- <thing 1>
- <thing 2>

### Out of scope (explicitly)
- <thing the reader might expect but we are NOT doing>
- <thing postponed to a follow-up>

## 3. Constraints
- <Tech stack + versions (reference project-rules-file for the stable part)>
- <Performance / latency / size budgets>
- <Compliance / security requirements>
- <Deadlines, if hard>

## 4. Open questions
- <Explicit list of questions the human must answer before we move to Plan>
- <Any ambiguity you surfaced but did not resolve>

## 5. Success criteria
- <Measurable signal 1: "p95 request latency under 200ms">
- <Measurable signal 2: "test coverage on new code >= 80%">
- <Measurable signal 3: "zero CVEs flagged high/critical in dependency audit">

## 6. Risks
- <Risk: description / likelihood / mitigation>

## 7. References
- <Link to issue / ticket / design doc / ADR>
- <Link to related prior art in the repo>
```

## Approach document

```markdown
# Plan: <Feature>

## Approach
<3-5 sentences describing how we will solve it. Name the key design decisions.>

## Dependency graph
<The map from above, or a list>

## Technical decisions
- <Decision 1: chose X over Y because ...>
- <Decision 2: reusing existing pattern from src/...>

## Testing strategy
<Unit / integration / e2e mix. Where tests will live. What each layer validates.>

## Rollout
<Feature flags? Migrations? Sequenced deploys? Backfills?>

## Lifecycle coverage
<Security, compliance, rollback, observability, support and ownership.
 Mark irrelevant concerns N/A with a reason.>

## Traceability
| Requirement / risk | Task | Verification | Status |
|---|---|---|---|

## Risks revisited
<Anything the codebase reading revealed that was not in the spec>
```

## Task template

```markdown
## Task N: <imperative title>

**Description**: one paragraph — what this accomplishes.

**Acceptance criteria** (observable, testable):
- [ ] <specific condition>
- [ ] <specific condition>

**Verification**:
- [ ] Tests pass: `<exact test command>`
- [ ] Build succeeds: `<exact build command>`
- [ ] Manual check: <what to look at>

**Dependencies**: <task numbers this depends on, or "None">

**Traces to**: <requirement, success criterion, or risk ID>

**Files likely touched**:
- `<path>`
- `<path>`
```

## Worked example: "user creates and lists tasks"

```markdown
## Task 1: Tracer — render "No tasks" page
- Route /tasks returns page with "No tasks yet" (empty state).
- Verification: `curl localhost:3000/tasks | grep "No tasks"`.
- Deps: none.

## Task 2: DB migration — tasks table
- Columns: id, user_id, title, status, created_at, completed_at.
- Indexes: (user_id, created_at DESC).
- Verification: `pnpm prisma migrate dev` succeeds; `prisma.task.create` in REPL works.
- Deps: none.

## Task 3: POST /tasks (create)
- Zod body schema, ownership-scoped insert.
- Returns 201 + row; 422 on invalid body.
- Tests: happy path + validation error.
- Verification: unit test + curl happy path.
- Deps: 2.

## Task 4: GET /tasks (list, paginated, owned)
- Tests: empty / populated / pagination / cross-user isolation.
- Deps: 2.

## Task 5: UI — NewTaskForm + submission
- Uses React Hook Form + Zod; optimistic insert.
- Deps: 3.

## Task 6: UI — TaskList renders real data
- Loading / empty / populated states.
- Deps: 4.

## Task 7: Integration test covering full flow
- Deps: 5, 6.
```
