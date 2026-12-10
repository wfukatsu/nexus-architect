---
title: "Domain Event Catalog"
schema_version: 1
phase: "Phase 3: Design"
skill: design-aggregate
completed_by: design-microservices
generated_at: "2026-11-15T22:45:00Z"
mode: "auto"
input_files:
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/context-map.md
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/target-architecture.md
---

## ELI5 — the short version

Think of this as the shop's noticeboard (an analogy). It lists every announcement a desk may pin up,
which other desks read it, and the promise that comes with it. Checkout pins up "new order" and
"order paid". The points desk and the e-mail desk would read them, if those desks are approved.
Stock and payment answers go straight back to checkout and are not pinned up for everyone.

**What it means for you**
- Only two announcements leave the checkout desk today: a new order, and an order that is paid.
- Each announcement may arrive twice. Readers recognise repeats by the order number plus the
  kind of announcement, so points are never awarded twice.
- Product and account announcements are not on the board yet, because those records were not
  designed as units with their own rules.

**What you are asked to decide**
- OQ-003: whether the points and e-mail desks exist. Until then their subscriptions are only
  candidates.
- OQ-021 and OQ-022: whether products and accounts need rules of their own, which would put their
  announcements on the board.

## Scope

Derived from `aggregate-manifest.json` (3 aggregates, 11 events) and the relationships R-01 … R-10
of `context-map.md`. A consumer is an asynchronous subscriber in another context. Replies to a
command the caller issued are `internal`. No `api-style-decisions.json` or `asyncapi/` exists yet,
so this classification follows the context map. `design-microservices` completed the consumer
side (see "Consumer side — design-microservices" below), and `design-api` emits AsyncAPI from the
`published` entries.

**Idempotency key.** All Ordering events would key on `orderId`. That collides across
`OrderPlaced` and `OrderConfirmed` for the same order. The key value is therefore scoped as
`orderId + eventType`. `design-api` copies this value and decides the consumer's dedup rule in its
ADR.

## Consumer side — design-microservices

Completed against `target-architecture.md` (ADR-011 service split, ADR-012 checkout mechanism,
ADR-013 integration per edge):

- The consumers drawn by the context map are confirmed: `OrderPlaced` → `notification-service`,
  `OrderConfirmed` → `notification-service` and `loyalty-service` (both conditional, OQ-003), and
  → Fulfilment (no service until OQ-006). No consumer was added.
- **Delivery mechanism**: each event is written to the `ordering` namespace's outbox table in the
  same ScalarDB transaction as the state change (TX-A for `OrderPlaced`, TX-B for
  `OrderConfirmed`), relayed to a message broker, at-least-once; consumers deduplicate on the
  catalog's `orderId + eventType` key (ADR-013).
- Inventory and Payment events stay `internal`: they are synchronous replies inside the checkout
  global transactions (ADR-012), not subscriptions.
- `OrderCancelled` stays `internal`: release and refund run inside the settle / cancel
  transactions, not in a subscriber.
- `ProductRegistered` stays an orphan (OQ-021); the target architecture routes it Catalog →
  Inventory through the catalog outbox once Product is modeled.

## Ordering (publisher: Order)

| Event | Consumers | Relationship | Purpose | Delivery | Idempotency key | Version / evolution |
|-------|-----------|--------------|---------|----------|-----------------|---------------------|
| OrderPlaced | Notification (candidate, OQ-003) | published-language (R-06) | admin notification of each new order (BR-13) | at-least-once | orderId + eventType (OrderPlaced) | 1 / additive-only |
| OrderConfirmed | Notification (candidate, OQ-003) | published-language (R-06) | order confirmation e-mail (BR-13) | at-least-once | orderId + eventType (OrderConfirmed) | 1 / additive-only |
| OrderConfirmed | Loyalty (candidate, OQ-003) | published-language (R-07) | award ⌊totalAmount ÷ 100⌋ points once per order (BR-12) | at-least-once | orderId + eventType (OrderConfirmed) | 1 / additive-only |
| OrderConfirmed | Fulfilment (candidate, OQ-006) | customer-supplier (R-08) | start shipment, only if BC-8 becomes separate (ADR-005) | at-least-once | orderId + eventType (OrderConfirmed) | 1 / additive-only |

Payloads: `OrderPlaced` — orderId, customerId, lines[].productId, lines[].quantity,
lines[].unitPrice, totalAmount, placedAt. `OrderConfirmed` — orderId, customerId, totalAmount,
confirmedAt.

## Internal events

These events have no asynchronous subscriber in another context, so there is no edge to draw.

| Event | Publisher | Context | Payload | Why internal |
|-------|-----------|---------|---------|--------------|
| OrderCancelled | Order | Ordering | orderId, customerId, reason, cancelledAt | Named as published in the BC-1 canvas, but no context-map relationship subscribes to it. design-microservices may add a consumer (e.g. refund or stock return, OQ-017) |
| OrderShipped | Order | Ordering | orderId, shippedAt | Fulfilment is folded into Ordering (ADR-005, OQ-006) |
| OrderDelivered | Order | Ordering | orderId, deliveredAt | Same as OrderShipped |
| StockReserved | StockRecord | Inventory | productId, orderId, quantity, availableStock | Reply to Ordering's ReserveStock |
| ReservationCommitted | StockRecord | Inventory | productId, orderId, quantity, onHandQuantity | Reply to Ordering's CommitReservation |
| ReservationReleased | StockRecord | Inventory | productId, orderId, quantity, availableStock | Reply to Ordering's ReleaseReservation |
| PaymentCharged | Payment | Payment | paymentId, orderId, amount, chargedAt | Reply to Ordering's ChargePayment |
| PaymentFailed | Payment | Payment | paymentId, orderId, amount, reason, failedAt | Reply to Ordering's ChargePayment |
| PaymentRefunded | Payment | Payment | paymentId, orderId, amount, refundedAt | Reply to Ordering's RefundPayment |

The Inventory and Payment replies become `published` only if OQ-002 / OQ-026 replace the
shared-cluster global transactions with an asynchronous saga (ADR-012 fallback).

## Publisher → consumer edges

```mermaid
flowchart LR
    ORD["Ordering"]
    NTF["Notification (candidate)"]
    LOY["Loyalty (candidate)"]
    FUL["Fulfilment (candidate)"]
    ORD -->|"OrderPlaced"| NTF
    ORD -->|"OrderConfirmed"| NTF
    ORD -->|"OrderConfirmed"| LOY
    ORD -.->|"OrderConfirmed"| FUL
```

## Open Items

Orphan events: events the design documents name but no modeled aggregate declares.

| Event | Named in | Reason |
|-------|----------|--------|
| ProductRegistered | bounded-contexts-redesign.md; context-map.md (R-05); domain-story-catalog.md | Product was not modeled, because no input states a multi-attribute invariant (OQ-021). It would be published to Inventory (conformist, R-05) and triggers `StockRecord.openStockRecord` |
| ProductDeactivated | bounded-contexts-redesign.md; domain-story-catalog.md | Product was not modeled (OQ-021) |
| PriceChanged | bounded-contexts-redesign.md; domain-story-catalog.md | Product was not modeled (OQ-021) |
| CustomerRegistered | bounded-contexts-redesign.md (BC-5) | Account and Customer were not modeled (OQ-022); naming TBD (OQ-004) |
| PointsAwarded | bounded-contexts-redesign.md (BC-7) | PointsAccount was not modeled, because BC-7 Loyalty is a candidate context (OQ-003) |
| ReservationRejected | bounded-contexts-redesign.md (BC-2); domain-story-inventory.md | A rejected reserveStock commits nothing. This is the error reply `insufficient-stock`, not a published fact |

Other open points:

- Every consumer is a candidate context (BC-6, BC-7: OQ-003; BC-8: OQ-006). If OQ-003 answers
  "out of scope", `OrderPlaced` loses its only consumer and becomes `internal`.
- The delivery mechanism is decided: transactional outbox plus relay (ADR-013, proposed until OQ-025).
