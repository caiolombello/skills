# Mocking, test pyramid, and running tests fast

Load this when deciding what to mock, which test level to write, or how to speed up the test loop.

## Mocking — use sparingly

**Mock at boundaries, not internals.** Mocks that replace internal collaborators couple your tests to the wrong thing.

| Mock it | Do not mock it |
|---------|----------------|
| Network / HTTP calls | Your own pure functions |
| Databases (unless a real test DB is trivial) | Internal service classes |
| Time (`Date.now`, `setTimeout`) | Business logic |
| Random / UUID generation | Data structures |
| Third-party SDKs at the boundary | Your own domain types |

Prefer real collaborators wherever fast. An integration test with a real in-memory SQLite beats a unit test with 10 mocks.

If a test needs >3 mocks to run, the code is probably coupled — consider refactoring the code, not the test.

## Test pyramid — rough guide

```
        /\
       /E2E\       small — expensive, slow, flakier
      /------\
     / Integ. \    medium — real DB / filesystem, mocked external APIs
    /----------\
   /   Unit     \  many — pure logic, fast, deterministic
  /--------------\
```

- **Unit tests** cover pure logic. Fast, many, deterministic.
- **Integration tests** exercise real boundaries (DB, filesystem). Fewer, slower, higher value per test.
- **E2E tests** prove full user flows. Expensive and flaky — keep to smoke-level coverage of critical journeys.

If a unit test suffices, do not write an integration test. If an integration test suffices, do not write an e2e.

## Running tests fast

- Run a single failing test first: `pytest path/to/test.py::test_name`, `vitest run -t "name"`, `go test ./pkg -run TestName`.
- Use the project's watch mode for the inner loop.
- Isolate flaky tests to rule out parallel pollution: Jest `--runInBand`, Vitest `--no-file-parallelism`, pytest `-p no:xdist` (or `-n0` with pytest-xdist).
- While debugging, stop at the first failure; run the full suite before merge.
