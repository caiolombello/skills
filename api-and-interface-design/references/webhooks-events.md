# Webhooks and event bus rules

Load when designing outbound webhooks or events/messages on a bus or broker.

## Webhooks

- **Signed payloads.** HMAC-SHA256 over the body with a shared secret; signature in a header. Consumers verify before trusting.
- **Idempotency keys** in the payload; retries are expected.
- **Timestamps** in the signature base to prevent replay attacks.
- **Retry policy** documented — consumers need to know to make the endpoint idempotent.
- **Event type in the envelope**, not the URL. Lets consumers dispatch by type.

## Event bus / messaging

- **Schemas are contracts.** Use Avro / Protobuf / JSON Schema with a schema registry.
- **Forward and backward compatibility.** Old consumers must tolerate new fields; new consumers must tolerate old events.
- **Event naming**: past tense, noun-verbed. `UserActivated`, `InvoicePaid`. Present tense is a command.
- **Idempotency key** in the envelope so consumers de-dup.
- **No personal or sensitive data in plaintext** unless the bus is explicitly encrypted. See [`security-hardening`](../../security-hardening).
