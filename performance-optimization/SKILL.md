---
name: performance-optimization
description: "Use when something is slow or a latency, throughput, or build-time budget or SLO is at risk, in apps, APIs, databases, builds, or CI. Measure and profile before tuning. Not for capacity planning or correctness bugs."
---

<!-- Inspired by addyosmani/agent-skills performance-optimization (MIT). See ../CREDITS.md -->

# Performance Optimization

**Measure before optimizing.** Every shortcut past measurement produces complexity that costs more than the performance it gains. The core discipline is the same across frontend, backend, database, and build:

```
MEASURE → IDENTIFY → FIX → VERIFY → GUARD
```

Intuition is wrong often enough that the only useful bias is "I do not know the bottleneck yet — I will measure". Applies at every scale, from a 10ms function to a 10-node service.

## When to use

- The user reports something is slow — page load, API, query, job, build.
- A performance budget or SLO is at risk.
- A regression is suspected (deploy caused latency to double).
- A feature is being designed that is clearly performance-sensitive.

### When NOT to use

- Code is not slow, there is no budget, and nobody is complaining. **Do not speculatively optimize.**
- Capacity / scaling limits → [`observability`](../observability) for saturation / USE.
- Correctness bug that happens to be slow → [`diagnose`](../diagnose) first; performance afterward.

## The workflow

### 1. Measure

Establish a **baseline** before touching anything. Two complementary approaches; use both when applicable.

- **Synthetic** — controlled, reproducible. Lighthouse, DevTools Performance, `wrk`, `k6`, `hyperfine`, benchmark harness. Good for CI regression detection and isolating a specific code path.
- **Real-user / production** — actual production load. RUM libraries (`web-vitals`), APM (Datadog, New Relic, Honeycomb), Prometheus histograms at the LB. Required to validate that a fix actually improved user experience.

Use synthetic results to investigate and compare local changes. To claim a real-user or production improvement, corroborate with suitable end-to-end/production evidence when available: cold caches, network, devices, and load distributions can change the result. Do not turn unavailable production access into a reason to invent evidence or write to active systems.

### 2. Identify the bottleneck

Use the symptom to pick a probe:

```
Slow first page load?        → Bundle size, critical-path rendering, LCP breakdown
Slow interaction?            → INP, main-thread blocking, hydration
Slow API?                    → Request span — DB query / external call / CPU?
Slow query?                  → Query plan, indexes, row counts, N+1 detection
Slow build / test?           → Bundler profile, test parallelism, cache invalidation
Slow cold start?             → Module resolution, init code, layer size
Memory growth over time?     → Heap snapshots, GC logs, retained size
```

Stop at the **first** bottleneck that accounts for a meaningful share of the time. Optimizing the second when the first dominates is wasted work.

### 3. Fix

One change at a time. Re-measure after each. Optimizations that compound are fine; optimizations that cannot be individually verified hide regressions.

### 4. Verify

Before trusting a number, check measurement validity:

- Confirm the intended work occurred inside the timed interval and its output is correct. Await promises, consume lazy results, and verify meaningful work counts; a no-op, cache hit, early rejection, or discarded computation can look fast.
- Count errors, non-success responses, timeouts and retries alongside timing. Fewer successful operations is not a speedup for the same workload.
- Name the limiting resource/path from evidence and ensure both sides have comparable configuration, inputs and reasonable tuning. Check whether the claimed gain is possible given the optimized part's share of the whole.
- Repeat under controlled conditions, alternating or randomizing comparisons where useful to reduce warmup/cache/drift bias. Report sample count and spread as well as a central value; choose repetitions/statistics appropriate to noise and cost, not a magic minimum that guarantees significance.
- Relate a microbenchmark to the end-to-end path a user waits for. If successful work, comparability, or measurement uncertainty cannot be established, report inconclusive and the missing evidence instead of a confident speedup.

Keep raw runs and command/environment/revision pointers in a suitable existing artifact or scratch record. A short report should identify the metric/unit, result, variation, meaningful error/work counts, limiter and scope. See [source credits](../CREDITS.md).

Re-run the same measurement and qualify the conclusion:
- **Distinguishable from noise** with a suitable uncertainty/statistical analysis; repeating a run alone does not establish significance.
- **Within the measured environment and workload.** Controlled synthetic/local findings support bounded local claims; user/production claims need suitable end-to-end or production-like evidence and actual production observation when claiming a deployed improvement.
- **On the relevant metric** for the claim (for example p95 latency or LCP, rather than an unrelated mean or load event).

If the number did not move, undo the change. "Felt faster" is not measurement.

### 5. Guard

Prevent regression:
- Add a benchmark to CI, fail on regression beyond a threshold.
- Add an SLO / burn-rate alert for the production signal.
- Add a test for the specific pathological input (N=100k, nested depth, etc.).

See [`observability`](../observability) for SLO + burn-rate patterns, [`test-driven-development`](../test-driven-development) for adding the guard test.

## Domain references

Load the one that matches the symptom from step 2:

- [`references/frontend.md`](references/frontend.md) — page load, interaction, layout shift, bundle size (Core Web Vitals thresholds, tools, common wins).
- [`references/backend.md`](references/backend.md) — API latency, throughput, saturation, profiling, serverless cold starts.
- [`references/database.md`](references/database.md) — slow queries, N+1, indexes, pagination, pools.
- [`references/build-ci.md`](references/build-ci.md) — slow builds, tests, and CI pipelines.

## Cost as a perf signal

Slow systems are often expensive systems. When optimizing, watch for "this is fast enough but costs 10x what it should":
- Unused instances / replicas / read replicas.
- Over-provisioned memory when CPU is the bottleneck (or vice versa).
- Cardinality / log volume explosion — see [`observability`](../observability).
- Hot code path creating too many short-lived allocations.

## The measurement stack

Choose measurement and operational guardrails to fit the system, consequence, and performance claim. For a local CLI, script, build, or isolated code path, a repeatable local baseline and before/after measurement may be sufficient. Add production telemetry, CI benchmarks, an SLO, and regression alerts when the system is operated in production, the path is performance-sensitive, or its risk warrants those controls. Do not create infrastructure solely to satisfy this checklist.

The Guard step lists the usual controls (CI benchmark, SLO, burn-rate alert); profiling in development and measurement in production (APM, OpenTelemetry, `web-vitals`) are the two measurement sources from step 1.

Without evidence appropriate to the claim, do not make that claim. A bounded local measurement supports a conclusion about that environment and workload; claims about production user experience require suitable production evidence.

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|-------------|
| "Let me add some caches" without measuring | New consistency bugs; the bottleneck was elsewhere |
| Micro-optimizing a 0.1% hot path | Zero impact, new complexity |
| Rewriting language / framework before measuring | Huge risk, often finds the bottleneck unchanged |
| Tuning based on mean, not p95/p99 | Tail users still suffer |
| Synthetic benchmark as the only signal | RUM disagrees; fix does not help real users |
| Optimizing one request in isolation, ignoring concurrency | Fix shifts the bottleneck to locks / connection pool |
| Adding indexes reflexively | Write throughput regresses; disk grows |
| `select *` + in-memory filter | Drags a lot more data than needed |
| "Scale horizontally" to mask a hot-path bug | Bill grows; bug still there |
| Not locking a regression test / benchmark into CI | Next PR re-regresses silently |

## Interaction with other skills

- [`observability`](../observability) — SLIs / SLOs / burn-rate alerts are how you know the perf work worked in production.
- [`diagnose`](../diagnose) — bug that happens to be slow; use diagnose first, then this skill for the bottleneck.
- [`test-driven-development`](../test-driven-development) — performance regression tests / benchmarks in CI.
- [`code-review`](../code-review) — the "performance" axis of review. Reviewers can check that perf changes include measurements.
- [`docs-verified-coding`](../docs-verified-coding) — verify framework perf APIs against docs; do not invent them.
- [`deploy-safety`](../deploy-safety) — perf fixes ship as any other change, with canary and rollback.
- [`github-actions-workflows`](../github-actions-workflows) / [`gitlab-ci-workflows`](../gitlab-ci-workflows) — where benchmarks and bundle-size checks live.

## Verification checklist

Before claiming a perf fix is done:

- [ ] I captured a baseline measurement before any change.
- [ ] I identified the specific bottleneck (not "the app is slow in general").
- [ ] I changed one thing at a time; re-measured after each.
- [ ] The improvement is on the metric that matters (p95 latency, LCP, throughput), not the mean.
- [ ] The evidence matches the claim: local results are labeled with their environment and workload; production claims use suitable production evidence.
- [ ] Repeated runs or statistical analysis are used when noise, effect size, or decision risk makes them material; report uncertainty when they are not warranted or feasible.
- [ ] A benchmark, SLO, or alert guards the fix when appropriate to the operated system and risk.
- [ ] No code was added "just in case" — every change traces back to the measurement.
- [ ] Costs did not balloon elsewhere (memory, disk, cloud bill).
