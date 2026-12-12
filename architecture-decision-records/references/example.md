# Worked ADR example

Load when you want a complete, realistic ADR to model tone, length and level of detail on.

```markdown
# ADR 0004: Use feature flags for all user-visible behavior changes

- Status: Accepted
- Deciders: Platform team, Product engineering leads
- Date: 2024-08-14
- Tags: release, risk-management

## Context and problem statement

Our current release process ships behavior changes as code deploys. Rollback
requires re-deploying the previous version, which takes ~6 minutes and blocks
the deploy pipeline. Two recent SEV-2s (2024-07-02, 2024-07-29) had user
impact that would have been resolved in seconds with a flag flip.

## Decision drivers

- Reduce time-to-mitigate for SEV-1 and SEV-2 product bugs.
- Allow product to A/B test without a code change per experiment.
- Keep operational overhead bounded (we cannot afford a heavyweight platform).

## Considered options

1. LaunchDarkly SaaS.
2. Unleash self-hosted.
3. Home-grown flag table + Redis cache.

## Decision outcome

Chosen option: **Unleash self-hosted**, because it meets all drivers while
staying inside our existing infra envelope and avoids per-seat SaaS costs
that scale badly with our headcount plan. Team has Postgres + Docker
Compose baseline skills to run it.

### Consequences

- **Positive**: flag flip measured in seconds; experiment framework comes for free.
- **Positive**: no per-seat cost growth; self-hosted on existing RDS.
- **Negative**: one more service to run, patch, and monitor.
- **Negative**: flag rot will happen without a cleanup policy — mitigation in ADR 0005.
- **Neutral**: engineering culture shift — code paths must be structured around flags.

## Pros and cons of the options

### Option 1: LaunchDarkly SaaS

- ✓ Fully managed; zero ops.
- ✓ Rich targeting and experimentation UI.
- ✗ Per-seat pricing scales badly with headcount plan (~$NN/seat/month).
- ✗ PII in flag evaluation payload raises compliance review.

### Option 2: Unleash self-hosted

- ✓ Open source; no per-seat cost.
- ✓ Good SDK coverage (Node, Go, Python, Java).
- ✓ Runs on existing Docker + RDS.
- ✗ We own ops, patching, observability.
- ✗ Smaller targeting feature set than LaunchDarkly.

### Option 3: Home-grown flag table

- ✓ Fully under our control.
- ✗ Re-inventing features (variants, targeting rules, kill switches).
- ✗ No SDK ecosystem; each language needs new client code.
- ✗ Operational burden grows with feature requests.

## Links

- [Incident postmortem 2024-07-02](../incidents/2024-07-02-checkout-5xx.md)
- [Unleash documentation](https://docs.getunleash.io/)
- [ADR 0005: Feature-flag lifecycle and cleanup policy](./0005-feature-flag-lifecycle.md)
```
