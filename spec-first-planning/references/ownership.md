# Deciding where a responsibility belongs

Load this when a change crosses module or service boundaries and you must choose between keeping the responsibility, moving it to an existing service, or extracting a new one.

When a change crosses module or service boundaries, trace current callers, business rules, write paths and transaction boundaries. Identify who owns the data and invariants and which changes already require coordination. Judge maintainability by how easily a future change can be understood, made in one place, tested and released.

- **Current service.** Keep the responsibility in a cohesive internal module when it shares data invariants, transactions, ownership or a release lifecycle with the current service. Give the module an explicit interface and keep the business rule in one place.
- **Existing service.** Move the responsibility when another service already owns the capability and its data and can meet the contract, availability and capacity needs of the new callers. Use its supported interface and verify consumer compatibility before moving traffic or writes.
- **New service.** Extract a service when a cohesive capability has clear data and operational ownership and a concrete need for independent scaling, deployment, security isolation or failure isolation. Check that the benefit covers remote calls, latency and partial failures, data consistency, on-call and deployment overhead. Prefer an internal module when coupling would still force coordinated releases or routine writes to another service's data.

For a material move, name the owner and source of truth, verify real consumers and contract compatibility, and plan migration, cutover, rollback and observability.
