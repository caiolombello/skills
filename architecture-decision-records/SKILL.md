---
name: architecture-decision-records
description: "Use when recording consequential technical decisions, policies, trade-offs, or reversals as concise, versioned ADRs. Avoid trivial, local, easily reversible choices."
---

# Architecture Decision Records (ADRs)

An ADR is a short record, with an immutable body, of a technical decision: **what we decided, why, what else we considered, and what the consequences are**. Typically 1-2 pages of Markdown under `docs/adr/` (or equivalent), committed with the code it governs.

ADRs exist because the *reasoning* behind a decision usually outlives the people and context that produced it. Six months later the commit author is gone, the spec is gone, the Slack thread is gone — the ADR is still there.

## When to write an ADR

Write an ADR when a decision has **long-term consequences** and no obvious home. Concretely:

- Choosing a framework, database, messaging system, or core library.
- Adopting or rejecting an architectural pattern (event-driven, CQRS, multi-tenancy model, DDD, hexagonal, ...).
- Setting a policy that every service in the org must follow (logging format, auth model, SLO defaults).
- Accepting a deliberate trade-off ("we chose eventual consistency here because...").
- Reversing or replacing a prior decision.
- An outcome of [`spec-first-planning`](../spec-first-planning) or [`doubt-driven-review`](../doubt-driven-review) where the decision is load-bearing.
- A [`throwaway-prototype`](../throwaway-prototype) converged on an answer worth recording before deleting the prototype.

### When NOT to write an ADR

- Bikeshed-level style choices the formatter enforces.
- Temporary workarounds — put a code comment.
- Reversible UI tweaks, copy changes.
- Decisions that affect only one file and will not propagate.
- Personal preferences that the project does not enforce.

If removing the ADR six months later would not change anyone's behavior, it should not exist.

## Where they live

- `docs/adr/` at the repo root, or `docs/architecture/decisions/` — whatever the org standard is.
- Filenames: `NNNN-short-kebab-title.md` — zero-padded numeric prefix + kebab description.
  - `0001-use-postgresql-for-transactional-data.md`
  - `0002-event-driven-with-kafka-for-fanout.md`
- Numbering is **global within the repo**, monotonically increasing. Do not renumber.
- Committed with the change they describe, not after.
- Linked from `AGENTS.md` / `CLAUDE.md` / project rules file so the agent knows they exist — see [`project-rules-file`](../project-rules-file).

## Format — MADR-style (default)

[MADR — Markdown Architectural Decision Records](https://adr.github.io/madr/) is the de-facto modern format: predictable, scannable, AI-friendly. Sections: Context and problem statement, Decision outcome, Consequences (plus Decision drivers, Considered options and Pros and cons when the decision has real options). Use the same **Decision outcome** heading in every ADR so tools and agents can find the decision.

- Exact layouts (minimal and expanded): [`references/madr-template.md`](references/madr-template.md). Read when writing a new ADR.
- A complete worked ADR: [`references/example.md`](references/example.md). Read to calibrate length and tone.

## Lifecycle and status

The decision record's body is append-only: do not rewrite the rationale or consequences of a decided ADR. A narrowly scoped lifecycle exception permits updating only its status/relationship metadata to record that it was superseded. Instead:

| Status | Meaning |
|--------|---------|
| `Proposed` | Under discussion. Not yet in effect. |
| `Accepted` | Effective. The project follows this. |
| `Deprecated` | No longer recommended, but still present. Usually replaced by a newer ADR. |
| `Superseded by ADR-NNNN` | A later ADR replaces this one. Old ADR stays for the history. |

### Superseding an ADR

When a decision changes, **write a new ADR** that supersedes the old one. Do not edit the old decision's body; update only its status/relationship metadata, the explicit lifecycle exception above.

In the old ADR, update only the front matter:

```markdown
- Status: Superseded by [ADR 0017](./0017-switch-to-cockroachdb.md)
```

In the new ADR, include a **Relationship** section pointing back:

```markdown
## Relationship

Supersedes [ADR 0008: Use PostgreSQL for transactional data](./0008-use-postgresql-for-transactional-data.md).

### What changed and why

<2-4 sentences on what forced the replacement>
```

This pattern preserves history. Future readers can follow the chain and understand how the current state evolved.

## Writing a good ADR

### Title

- Imperative or declarative, **not** a question: "Use Postgres for transactional data", not "Which database should we use?".
- Short enough to fit a filename (`<= 60 chars`).
- Specific enough to tell two adjacent ADRs apart.

### Context

- 2-4 sentences. Enough context that a new hire two years from now can understand the situation without asking you.
- State the **forces** or **constraints** — compliance, latency targets, team skill, budget. This is what makes the decision defensible later.
- Include a pointer to the spec / issue / incident that triggered the decision.

### Decision outcome

- One paragraph. Imperative. "We use X." "We adopt Y for Z."
- Specific enough that there is no ambiguity about what "doing it" means.
- If the decision has conditions or exceptions, list them explicitly.

### Consequences

- Be honest about the downsides. An ADR that only lists positives is a sales pitch, not a decision record.
- Tie consequences to the decision drivers — "we accept slower writes (driver: prefer durability over throughput)".
- Include **operational** consequences (cost, ops complexity, on-call load), not only architectural ones.

### Options (when used)

- List at least **two serious alternatives** — "do nothing" is often one of them.
- For each, include 2-4 pros and 2-4 cons tied to the drivers.
- If you only considered one option, do not lie about having considered others. Just say so in the Context: "Given the team's existing Postgres expertise and the 4-week deadline, we did not evaluate other stores."

## Tooling

- [`adr-tools`](https://github.com/npryce/adr-tools) — bash-based; creates, links, supersedes.
- [`adr-manager`](https://adr.github.io/adr-manager/) — a GUI / web tool for MADR.
- Any agent with a rules file pointing at `docs/adr/` — the agent can grep, quote, and supersede.

Prefer `adr-tools` or its port for your stack. It automates the numbering and the supersedes link.

## Integration with the rest of the workflow

- The [`project-rules-file`](../project-rules-file) should reference the ADR directory and the convention for writing new ones: a 2-line "Decisions" section pointing at `docs/adr/`.
- [`code-review`](../code-review) — when a PR makes a decision that would have been worth an ADR, flag it as a finding and suggest the ADR.
- [`spec-first-planning`](../spec-first-planning) — the Plan phase's technical decisions often become ADRs by the end of the feature.
- [`diagnose`](../diagnose) / [`incident-response`](../incident-response) — "we did not know why X was this way" is almost always an ADR gap.
- [`throwaway-prototype`](../throwaway-prototype) — capture the answer of a prototype in an ADR before deleting the code.

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|--------------|
| ADR is 10 pages of background | Nobody reads it. Summarize; link the long version. |
| Mutating an accepted ADR to change the decision | Destroys history; readers cannot tell what changed or when |
| ADR with only "pros" | Signals advocacy, not decision. Low trust. |
| No alternatives listed | Reader cannot judge whether the choice was robust |
| Generic title ("Use a database") | Cannot locate, cannot search |
| No status field | Reader cannot tell if it is still in force |
| ADR exists but not linked from the rules file | Invisible to agents and new hires |
| ADRs stored on a wiki / Confluence outside the repo | Drifts from code, harder to version, often stale |
| Writing ADRs retroactively for every decision ever made | Noise drowns the signal |
| Writing ADRs for trivial choices | Noise drowns the signal |
| Numbering resets (two ADRs with the same number) | Breaks linking |

## Verification checklist

Before merging an ADR:

- [ ] Filename follows `NNNN-kebab-title.md`, with a unique monotonically increasing `NNNN`.
- [ ] Title is imperative and specific; fits on one line.
- [ ] Status, Deciders, Date are filled.
- [ ] Context is 2-4 sentences and names the forces driving the decision.
- [ ] At least two options considered (or the Context explicitly states why not).
- [ ] Consequences include honest negatives, not only positives.
- [ ] Links to the triggering issue / spec / postmortem.
- [ ] If this supersedes an older ADR, both ADRs reference each other and the old one's status is updated.
- [ ] ADR is referenced from the rules file or the architecture doc.
- [ ] The PR that introduces the ADR also includes the code / config change that enacts the decision, or references where it will land.
