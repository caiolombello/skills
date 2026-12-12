# MADR-style ADR templates

Load when writing a new ADR and you need the exact section layout (minimal or expanded).

## Minimal template

```markdown
# ADR NNNN: <short imperative title>

- Status: <Proposed | Accepted | Deprecated | Superseded by ADR-XXXX>
- Deciders: <names or roles>
- Date: YYYY-MM-DD
- Tags: <optional: e.g. data, security, api>

## Context and problem statement

<Describe the context and the specific question being decided, in 2-4 sentences. What is the situation? Why is a decision needed now?>

## Decision outcome

<One paragraph. The decision in plain language. Use imperative voice: "We use Postgres for transactional data", not "We will consider using Postgres".>

## Consequences

<Positive, negative, and neutral outcomes that follow from this decision. Honest trade-offs — not a marketing brochure.>

- **Positive**: <consequence>
- **Negative**: <consequence>
- **Neutral**: <consequence>
```

## Expanded template (use when the decision has real options)

Add these sections between **Context** and **Decision outcome** (the expanded form replaces the one-paragraph outcome with the chosen option):

```markdown
## Decision drivers

- <constraint, quality attribute, or goal this decision must satisfy>
- <...>

## Considered options

1. <Option A> — <one-line description>
2. <Option B> — <one-line description>
3. <Option C> — <one-line description>

## Decision outcome

Chosen option: **Option A**, because <primary reason tied to the drivers>.

### Consequences

<as above>

## Pros and cons of the options

### Option A — <name>

- ✓ <pro tied to a decision driver>
- ✓ <pro>
- ✗ <con>
- ✗ <con>

### Option B — <name>

- ✓ <pro>
- ✗ <con>

### Option C — <name>

- ✓ <pro>
- ✗ <con>

## Links

- [Related ADR NNNN: …](./NNNN-…​.md)
- [Spec / RFC / issue / design doc]
- [Upstream / vendor docs if the decision depends on them]
```
