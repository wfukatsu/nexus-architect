---
id: ADR-020
title: "RFC 9457 Problem Details is the only error envelope, with one project problem-type registry and idempotency keys on state-changing commands"
status: proposed
skill: design-api
decided_at: "2026-11-16"
upstream: [ADR-012, ADR-019, "reports/before/ec-monolith/issues-and-debt.md", "reports/01_analysis/actors-roles-permissions.md", "reports/03_design/scalardb-transaction.md"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-034", "OQ-028", "OQ-029", "OQ-033", "reports/03_design/api-specifications/problem-types.md", "reports/03_design/api-specifications/operation-contracts.md"]
schema_version: 2
---

## Context

The legacy controllers return JPA entities or Spring's default error page; there is no error
contract, a declined payment rolls back silently, and the order endpoints accept a customer id from
the request (IDOR, SEC-06). The target splits checkout across services and ScalarDB global
transactions (ADR-012), which adds failure kinds the caller must handle differently: an OCC conflict
is retryable, an insufficient-stock result is not, and an unknown commit outcome may have succeeded.

## Decision

We will return every non-2xx response as RFC 9457 Problem Details (`application/problem+json`) with
`type` URIs under `https://problems.ec-monolith.example/problems/` taken only from
`reports/03_design/api-specifications/problem-types.md` (23 kinds), standard extensions `errors`,
`trace_id`, `retry_after_ms`, `transaction_id` and `order_id`, and the ScalarDB exception mapping in
that registry. `UnknownTransactionStatusException` returns 503 with `Retry-After` on
Idempotency-Key protected operations and 500 with a named reconciliation read otherwise. Every
state-changing public command and the refund require an `Idempotency-Key`, with the record scoped to
the principal and written in the same transaction as the business write, and the ownership check
evaluated on the replay branch (404 for a foreign key). Objects the caller may not see are 404, never
403. Status `proposed` until OQ-034 is answered.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| A custom `{code, message}` envelope | A second envelope next to framework errors; clients cannot branch on a stable identifier |
| Problem Details with `about:blank` only | Clients could not tell insufficient stock from an OCC conflict, both 409 |
| No idempotency keys, rely on the state machine rejecting repeats | A retried placeOrder after a lost response would create a second order and a second charge |
| 403 for objects owned by another customer | Reveals existence (OWASP API1) |

## Consequences

Easier: one exception handler per service generated from the registry; contract tests assert
`type` values. Harder: idempotency records need tables in each namespace; design-scalardb's
schema has only the conditional `ordering.place_order_requests`, so `payment`, `catalog`, `customer`
and the ordering admin commands need idempotency tables (an open item for design-scalardb). The
state-machine documents (design-state-machine) default repeats to `reject`; with an
Idempotency-Key a repeat of the same request is replayed instead (OQ-028), which is a
review-consistency item, not an edit made here.
