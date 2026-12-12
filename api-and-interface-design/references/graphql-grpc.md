# GraphQL and gRPC rules

Load when designing or changing a GraphQL schema or a gRPC/Protobuf service.

## GraphQL

- **One schema, one source of truth.** No "internal" vs "external" schema drift.
- **Nullability is a contract.** Non-null fields force consumers to handle them. Do not flip a field from non-null to nullable as a "safe" change; it breaks clients.
- **Pagination via Relay Cursor Connections.** Standard, cross-tool.
- **Mutations return the modified object**, including fields the client might need to re-render. `input:` types are mutable; output types are the contract.
- **Persisted queries in production.** Client queries are registered; server rejects unknown ones. Cuts attack surface + allows query-plan optimization.

## gRPC / Protobuf

- **Field numbers are forever.** Never re-use. When you remove a field, keep the number reserved: `reserved 5, 6;`.
- **Default values have no wire representation.** Do not design semantics on "did the client send 0 vs omit it". Use wrappers (`google.protobuf.Int32Value`) or `optional` in proto3.
- **Oneof for mutually-exclusive states.** `oneof result { Success ok = 1; Error err = 2; }` beats "one of these fields will be set".
- **Service method names are imperative, not CRUD-y.** `CreateInvoice`, not `Create`.
- **Server streaming for long polls; bidirectional streaming for true conversations.** Do not overuse streaming for request/response — harder to load-balance.
