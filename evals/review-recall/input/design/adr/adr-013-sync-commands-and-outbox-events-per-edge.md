---
id: ADR-013
title: "Synchronous calls for checkout edges, events through a ScalarDB transactional outbox for reaction edges"
status: proposed
skill: design-microservices
decided_at: "2026-11-16"
upstream: [ADR-003, ADR-004, ADR-006, ADR-007, ADR-008, ADR-011, ADR-012, "reports/03_design/context-map.md#relationships", "reports/03_design/domain-event-catalog.json"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-003", "OQ-006", "OQ-021", "OQ-025", "reports/03_design/domain-event-catalog.md"]
schema_version: 2
---

## Context

The context map names ten relationships (R-01 … R-10) and leaves the integration style of R-02 / R-03 to this phase; ADR-004 leaves the reliable delivery of events ("an outbox or equivalent") to this phase. ADR-012 puts reserve and settle in ScalarDB global transactions, which only synchronous calls carrying the transaction id can join.

## Decision

We will integrate each edge as follows. **Synchronous** (REST/JSON or gRPC, decided per surface by design-api): R-01 Ordering → Catalog `GetProductsForCheckout` (read outside the transaction; price snapshot copied into the order line); R-02 Ordering → Inventory and R-03 Ordering → Payment commands, each carrying the global transaction id so the callee runs a branch. **Token, no call**: R-04 customer id from the identity provider's JWT. **Event-driven**: R-05 Catalog → Inventory `ProductRegistered` (orphan until OQ-021), R-06 / R-07 Ordering → Notification / Loyalty `OrderPlaced`, `OrderConfirmed`, R-08 Ordering → Fulfilment (deferred, OQ-006). Every event is written to an `outbox` table in the publisher's ScalarDB namespace **in the same transaction** as the state change it announces, relayed to a message broker by a relay process, delivered at-least-once, and consumed idempotently on `orderId + eventType` (the catalog's key); consumers record processed keys in their own store. Inventory and Payment replies stay synchronous responses (internal events). Status is `proposed`; OQ-025 promotes it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Event-driven choreography for reserve / charge / commit | Cannot join a ScalarDB global transaction; would force the saga fallback of ADR-012 |
| Synchronous calls from Ordering to Notification and Loyalty | Ordering would depend on every new consumer and a mail outage could fail checkout (ADR-004) |
| Publish to the broker directly after commit (no outbox) | A crash between commit and publish loses `OrderConfirmed` — points and e-mails silently missing |
| Change data capture from the database log | Ties the event contract to ScalarDB's internal record format (transaction metadata columns) and to one storage backend |

## Consequences

Easier: checkout stays one request with immediate success or failure; reaction contexts can be added without touching Ordering. Harder: each publisher runs an outbox relay; consumers must be idempotent; the broker becomes infrastructure (product choice for design-infrastructure). design-api emits AsyncAPI channels for the `published` catalog entries and decides the consumers' dedup rule; design-scalardb adds the outbox table per publishing namespace.
