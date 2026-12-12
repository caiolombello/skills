# Feedback-loop catalogue, non-deterministic bugs, performance branch

Load when the first three ways to build a loop in SKILL.md do not fit, when the bug is intermittent or timing/state dependent, or when the symptom is a performance regression.

## Contents

- More ways to construct a loop (items 4-10)
- Non-deterministic bugs
- Performance branch

## More ways to construct a loop (continue the numbering from SKILL.md, in roughly this order)

4. **Headless browser** (Playwright / Puppeteer) — drives the UI, asserts on DOM / console / network.
5. **Replay a captured trace** — save a real request / payload / event log to disk; replay through the code path in isolation.
6. **Throwaway harness** — minimal subset of the system (one service, mocked deps) that exercises the bug path with a single function call.
7. **Property / fuzz loop** — if the bug is "sometimes wrong output", run 1000 random inputs and watch for the failure.
8. **Bisection harness** — if the bug appeared between two known states (commit, dataset, version), automate "boot at state X, check, repeat" so `git bisect run` can drive it.
9. **Differential loop** — run the same input through old-version vs new-version (or two configs); diff outputs.
10. **HITL bash script** — last resort. If a human must click, drive them with a structured script and capture output that feeds back to the agent.

## Non-deterministic bugs

The goal is not a clean repro but a **higher reproduction rate**. Loop the trigger 100×, parallelise, add stress, narrow timing windows, inject sleeps.

```
Cannot reproduce on demand:
├── Timing-dependent?
│   ├── Add timestamps to logs around the suspected area
│   ├── Add artificial sleeps to widen race windows
│   └── Run under load / concurrency to increase collision rate
├── Environment-dependent?
│   ├── Compare runtime versions, OS, env vars
│   ├── Check for data differences (empty vs populated DB)
│   └── Try reproducing in CI where the environment is clean
├── State-dependent?
│   ├── Check for leaked state between tests / requests
│   ├── Look for globals, singletons, shared caches
│   └── Run the failing scenario in isolation vs after other ops
└── Truly rare?
    ├── Add defensive logging at the suspected location
    ├── Set up an alert on the error signature
    └── Document observed conditions and revisit when it recurs
```

A 50%-flaky bug is debuggable; 1% is not — keep raising the rate until it is.

## Performance branch

For performance regressions, logs are usually wrong. Instead:

1. Establish a **baseline measurement** (timing harness, `performance.now()`, profiler, query plan).
2. Apply the suspected change in isolation.
3. Measure again. Report the delta with the same harness.
4. Bisect. Measure first, fix second.
