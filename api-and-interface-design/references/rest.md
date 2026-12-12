# REST API rules

Load when designing or reviewing a REST/HTTP API: resource modeling, status codes, error bodies, pagination, idempotency, filtering, auth.

## Contents

- Resource modeling
- HTTP status codes
- Error body shape
- Pagination
- Idempotency
- Filtering, sorting, fields
- Authentication and authorization

## Resource modeling

- **Nouns, plural, hierarchical.** `GET /workspaces/{id}/projects/{pid}/tasks`.
- **Verb via method, not URL.** `DELETE /tasks/{id}`, not `POST /tasks/delete`.
- **Sub-resources for containment, not relationships.** Use `GET /tasks?project_id=X` rather than `GET /projects/{id}/tasks` if the same task can belong to multiple projects.
- **Actions that do not map to CRUD** — use a sub-resource: `POST /deployments/{id}/rollback`. Clearly named; not a GET with side effects.

## HTTP status codes — the minimum set

| Code | When |
|------|------|
| 200 | Success with body |
| 201 | Created; body contains the new resource; `Location:` header |
| 202 | Accepted; async work queued |
| 204 | Success, no body |
| 301 / 308 | Permanent redirect (308 preserves method) |
| 302 / 307 | Temporary redirect |
| 400 | Client error, malformed input |
| 401 | Missing / invalid authentication |
| 403 | Authenticated but not authorized |
| 404 | Resource does not exist (or you do not want to reveal it) |
| 409 | Conflict — concurrent update, unique violation |
| 410 | Gone — resource permanently removed |
| 412 | Precondition failed — `If-Match` etag mismatch |
| 422 | Validation error (more specific than 400) |
| 429 | Rate limited |
| 500 | Server error, unexpected |
| 502 / 503 / 504 | Upstream / unavailable / gateway timeout |

Prefer 422 over 400 for validation errors — more specific, clearer. Always include a machine-readable error body (see below).

## Error body shape — follow a standard

Use [RFC 9457 Problem Details](https://datatracker.ietf.org/doc/html/rfc9457) for JSON APIs. It is a stable standard and framework-supported.

```json
{
  "type": "https://example.com/errors/validation",
  "title": "Validation failed",
  "status": 422,
  "detail": "The 'email' field is required.",
  "instance": "/users",
  "errors": [
    { "field": "email", "rule": "required" },
    { "field": "age", "rule": "min", "min": 18 }
  ]
}
```

- `type` is a stable URI the consumer can switch on. Treat as part of the contract.
- `errors` is a list so the client can surface multiple problems at once.
- Never leak stack traces or internal details in `detail`.

## Pagination

Always paginate list endpoints. Never return unbounded arrays.

| Style | Good for | Watch out for |
|-------|----------|---------------|
| Cursor-based (often implemented as keyset on a sorted, stable key) | High-volume, append-heavy data (timelines, logs) | Can't random-access pages; tight coupling to the sort key |
| Offset/limit | Static tables, admin UIs | Skipping / duplicates on concurrent writes |

Cursor shape:

```json
{
  "data": [...],
  "next": "eyJjcmVhdGVkX2F0IjoiMjAyNS0wNS0wMSIsImlkIjoxNDJ9",
  "prev": null
}
```

`next` is opaque to the client — base64 an internal shape. Never expose "page 3" arithmetic as part of the contract; you lose flexibility to change the sort.

## Idempotency

Mutations that can be retried must be idempotent, or clearly unsafe.

- **GET, HEAD, OPTIONS** — safe and idempotent by definition.
- **PUT, DELETE** — idempotent.
- **POST** — not idempotent by default. If retries are expected (payments, create-resource), accept an `Idempotency-Key: <uuid>` header (a widely used convention; the IETF specification is still a draft) and de-duplicate server-side. Document the replay window.

## Filtering, sorting, fields

- Query params: `?status=active&sort=-created_at&fields=id,name`.
- Document exactly which fields are filterable / sortable. Do not let users sort by arbitrary columns — that is a query-plan hazard.
- Avoid overly flexible filter DSLs unless that is actually required. GraphQL or a dedicated search endpoint is better.

## Authentication + authorization

- **Auth in headers.** `Authorization: Bearer <token>`. Not query string, not body.
- **One scheme per API.** Do not mix API keys and OAuth bearers in the same surface.
- **Authz per endpoint.** See [`security-hardening`](../../security-hardening) A01 — "logged in" ≠ "allowed".
- **Rate limits** — return `429` with `Retry-After` and `RateLimit-*` headers (the `RateLimit-*` header fields are still an IETF draft; document what you send).
