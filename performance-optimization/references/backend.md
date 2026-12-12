# Backend performance: latency and throughput

Load this when an API, service, job, or serverless function is slow or does not scale, and you need signals, profilers, or common fixes.

## Signals to watch

- **Latency**: p50, p95, p99 from a histogram. Never just mean — tail latency drives user pain.
- **Throughput**: requests/sec a service sustains without regressing latency SLO.
- **Saturation**: resource utilization at which quality breaks (CPU, memory, connection pool, I/O wait).
- **Error rate**: 4xx, 5xx, timeouts. Errors under load are a perf problem.

See [`observability`](../../observability) for the four golden signals + SLO/burn-rate framework.

## Profiling

- **CPU profiler**: `py-spy`, `perf`, Go `pprof`, Node `--prof`, `clinic`, Java JFR. Flame graph gives you the hot path.
- **Heap snapshot**: Chrome DevTools heap, `heapy`, Go `pprof` heap. Shows retained memory.
- **Request tracing**: distributed traces (OpenTelemetry → Jaeger / Tempo / Honeycomb). Shows where the time goes across services.
- **Continuous profiling**: [Grafana Pyroscope](https://grafana.com/oss/pyroscope/), [Parca](https://www.parca.dev/) — always-on profiling in production.

## Common wins

- **Cache the hot read.** An hourly-consistent endpoint does not need per-request DB. Redis, Memcached, or an in-process LRU.
- **Batch upstream calls.** Hundreds of sequential calls → one batched call. Saves both latency and connection pool pressure.
- **Concurrent independent work.** `Promise.all`, `errgroup.Wait`, `asyncio.gather`. Sequential awaits on independent work is a common accidental serialization.
- **Connection pooling**. Do not create a DB connection per request.
- **Background async for non-critical work.** Write the response; enqueue the email / webhook / analytics.
- **Streaming / incremental response.** 1MB JSON response → stream as NDJSON or use HTTP streaming.
- **Compression** at the edge. Brotli > gzip for text.

## Language-specific cold starts

For serverless (Lambda, Cloud Run, Azure Functions):
- **Keep the package small.** Every dependency is startup cost.
- **Move init out of the handler.** Lazy-init what you do not always use; eager-init what you always use.
- **Provisioned concurrency / min-instances** for latency-sensitive endpoints.
- **Tune memory.** In Lambda, memory ~= CPU; more memory often means cheaper total cost.
