---
title: "Aggregate: Order"
schema_version: 1
phase: "Phase 3: Design"
skill: design-aggregate
generated_at: "2026-11-16T00:00:00Z"
aggregate: "Order"
mode: "auto"
input_files:
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/context-map.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/domain-code-mapping.md
  - reports/01_analysis/data-model-analysis.md
  - reports/04_stories/domain-story-ordering.md
  - work/context.md
---

## ELI5 — the short version

Think of an order as a sealed receipt (an analogy). Once the shop prints it, the items, their
prices and the total are fixed, even if the shelf price changes the next day. The only thing that
moves on is the stamp saying where the order stands: waiting, paid, cancelled, shipped or
delivered. The stamp can only move forward along fixed steps.

**What it means for you**
- A customer always pays the price shown at checkout. Later price changes never touch an
  existing order.
- The total is always the sum of the lines. The system works it out itself and never trusts a
  number sent in.
- An order cannot jump from waiting straight to shipped, and a cancelled order cannot come back.
- The stock and payment desks keep their own records. The order only holds their reference
  numbers.

**What you are asked to decide**
- OQ-018: whether each step of checkout is saved on its own and undone if a later step fails,
  or whether the order, the stock hold and the payment must succeed or fail together.
- OQ-006 and OQ-017: who ships orders, and whether a paid order can still be cancelled.

## Scope

**Bounded context:** BC-1 Ordering (Core, assumed; TBD (OQ-009)). **AGG-001.**

The Order aggregate is the unit of one customer's purchase: the order, its order lines with the
price snapshot, the total amount and the order status. One command writes one order; two customers
placing orders never contend on the same record.

This model was derived in `--auto` mode from the redesign canvas, the business rules BR-03 … BR-19,
the data model and the Ordering domain story. Nothing was confirmed with a domain expert.

**Candidates considered and deliberately not made aggregates in BC-1:**

| Candidate | What it is instead | Why |
|-----------|--------------------|-----|
| OrderItem / OrderLine | Interior entity of Order | Referenced by Order only (`order_items.order_id` FK, cascade ALL); no identity outsiders hold |
| Cart / cart item (T-28) | Command input of `placeOrder` (cart lines, S-02) | Never persisted; no identity, no lifecycle |
| Shipment (BC-8) | Not modeled; ship / deliver stay transitions of Order | ADR-005 folds Fulfilment into Ordering until OQ-006 |
| Customer (`Order.user`) | Reference `customerId` only | Another context's record (ADR-003, MD-04); the JPA association is removed |

## Boundary

| Member | Kind | Identity / Validation | Notes |
|--------|------|-----------------------|-------|
| Order | root | OrderId | Outsiders hold `orderId`: Payment (`payments.order_id`), Inventory reservations |
| OrderLine | entity | LineNo, local to Order | Holds productId, productName, unitPrice, quantity; never referenced from outside |
| Money | value object | amount >= 0; currency TBD (OQ-007) | Own value type in Ordering, no Shared Kernel (ADR-010) |
| Quantity | value object | integer > 0 (BR-19) | Units ordered (S-03 meaning b) |
| UnitPrice | value object | Money copied from Catalog's current price at `placeOrder`; immutable (BR-06) | Distinct from Catalog's current price |
| OrderStatus | value object | PENDING, CONFIRMED, CANCELLED, SHIPPED, DELIVERED | SHIPPED / DELIVERED TBD (OQ-006) |
| customerId | reference → Customer | ID only, from the authenticated principal | Customer is not modeled as an aggregate (OQ-022) |
| productId | reference → Product | ID only, on each OrderLine | Name and price copied as a snapshot at `placeOrder`; Product is not modeled as an aggregate (OQ-021) |

Order lines are bounded by the cart a customer submits in one request; the collection is not
open-ended.

## Invariants

| ID | Invariant | Violated by | Enforced |
|----|-----------|-------------|----------|
| INV-1 | totalAmount equals the sum over order lines of unitPrice × quantity (BR-07) | placeOrder | In the root's factory; the total is computed, never accepted as input |
| INV-2 | An order has at least one order line and every line's quantity is > 0 (BR-19, T-23) | placeOrder | In the root's factory, through the `Quantity` value object |
| INV-3 | An order line's productId, productName, unitPrice and quantity are fixed at placeOrder and never change (BR-06) | confirm, cancel, ship, deliver | In the root; lines expose no mutators after creation |
| INV-4 | Status changes only PENDING → CONFIRMED → SHIPPED → DELIVERED or PENDING → CANCELLED (BR-08, BR-18); CANCELLED and DELIVERED are terminal | confirm, cancel, ship, deliver | In the root, inside each command's transaction |

Rules that are recorded but are **not** invariants of this aggregate:

- **Only active products may be ordered (BR-03).** A guard of `placeOrder` evaluated against
  Catalog's checkout snapshot (`GetProductsForCheckout`). It reads another context, so it is a
  guard, not an invariant.
- **Reserve before charge, commit after charge (BR-09).** A rule between aggregates (Order,
  StockRecord, Payment), enforced by the checkout process. The mechanism is TBD (OQ-002, OQ-018).
- **Customers see only their own orders (BR-14).** An authorization rule on queries, captured
  as the `IsOwnedBy` specification.

### Examples

| Invariant | Kind | Given | When | Then |
|-----------|------|-------|------|------|
| INV-1 | positive | cart: product 1 ×2 at current price 89800, product 2 ×1 at 2980 | placeOrder | order PENDING, lines 2 × 89800 and 1 × 2980, totalAmount 182580; OrderPlaced |
| INV-1 | negative | lines 2 × 89800 and 1 × 2980 | placeOrder with a supplied totalAmount of 180000 | rejected: total-mismatch (the root computes the total) |
| INV-2 | positive | cart with one line: product 3 ×1 | placeOrder | order PENDING with one line of quantity 1; OrderPlaced |
| INV-2 | negative | cart with one line: product 3 × −2 | placeOrder | rejected: invalid-quantity; no order created |
| INV-3 | positive | PENDING order, line product 1 ×2 at 89800; Catalog later changes the price to 79800 | confirm | order CONFIRMED, line still 2 × 89800, total unchanged; OrderConfirmed |
| INV-3 | negative | PENDING order, line product 1 ×2 at 89800 | confirm carrying Catalog's current price 79800 for line 1 | rejected: order-lines-immutable (confirm takes no line data) |
| INV-4 | positive | order 1001 PENDING | confirm (charge succeeded) | order 1001 CONFIRMED; OrderConfirmed |
| INV-4 | negative | order 1002 CANCELLED | confirm | rejected: illegal-status-transition (CANCELLED → CONFIRMED) |
| INV-4 | negative | order 1003 PENDING | ship | rejected: illegal-status-transition (PENDING → SHIPPED) |

Amounts are shown as integers because the currency is TBD (OQ-007); the seed data's 89800 suggests
JPY, but this model does not assume it.

## Commands and Events

| Command | Creation | Actor | Guard | Preserves | Emits | Consistency |
|---------|----------|-------|-------|-----------|-------|-------------|
| placeOrder | yes (factory: cart lines, Catalog checkout snapshot, customerId from principal) | Customer (naming TBD (OQ-004)) | cart has ≥ 1 line; every product active (BR-03) | INV-1, INV-2 | OrderPlaced | local — **assumed** (OQ-018) |
| confirm | | Ordering checkout process, on PaymentCharged | status is PENDING | INV-3, INV-4 | OrderConfirmed | local — **assumed** (OQ-018) |
| cancel | | Ordering checkout process, on insufficient stock or declined charge | status is PENDING (cancellation after CONFIRMED TBD (OQ-017)) | INV-3, INV-4 | OrderCancelled | local — **assumed** (OQ-018) |
| ship | | Administrator — TBD (OQ-006) | status is CONFIRMED | INV-3, INV-4 | OrderShipped | local — **assumed** (OQ-018) |
| deliver | | Administrator — TBD (OQ-006) | status is SHIPPED | INV-3, INV-4 | OrderDelivered | local — **assumed** (OQ-018) |

**Factory.** `placeOrder` is the creation command. Three inputs must already hold at birth: the
cart lines (with Quantity > 0), the checkout snapshot from Catalog (name, current price, active
flag per product), and the customerId from the authenticated principal (never the request body,
SEC-06). The factory builds every OrderLine with its UnitPrice snapshot, computes totalAmount and
creates the order in PENDING. This is the same creation event `design-state-machine` models.

**Consistency classes — assumed.** No `scalardb-transaction.md` exists yet, so every command
defaults to `local`: each writes Order only. The checkout pipeline is
`placeOrder` → `StockRecord.reserveStock` → `Payment.chargePayment` → `confirm` →
`StockRecord.commitReservation`. It writes three aggregates in two (later three) contexts. This
model treats those writes as separate commands on their own aggregates. No `also_writes` is
declared. Whether the pipeline is a saga with compensation (`releaseReservation`,
`refundPayment`) or one `distributed` transaction owned by Ordering is TBD (OQ-018, OQ-002).
`design-scalardb` fixes the class through its TX- entries.

**Event payloads** carry IDs and values only:

| Event | Payload | Scope |
|-------|---------|-------|
| OrderPlaced | orderId, customerId, lines[].productId, lines[].quantity, lines[].unitPrice, totalAmount, placedAt | published (Notification, candidate) |
| OrderConfirmed | orderId, customerId, totalAmount, confirmedAt | published (Notification, Loyalty, Fulfilment — all candidates) |
| OrderCancelled | orderId, customerId, reason, cancelledAt | internal (no subscriber on the context map) |
| OrderShipped | orderId, shippedAt | internal (BC-8 folded into Ordering, ADR-005) |
| OrderDelivered | orderId, deliveredAt | internal |

## Specifications

| Specification | Predicate | Used by |
|---------------|-----------|---------|
| IsOwnedBy | order.customerId equals the customer id of the authenticated principal (BR-14) | GetMyOrders query, GetOrder query |

## Repository

`OrderRepository` is the only repository in BC-1. Lookups: `byId`, `byCustomerId` (order history;
fixes the N+1 access, DEBT-06). It loads the whole aggregate (order plus lines) and reads with
the transaction's consistency. The order and its lines form one OCC scope; under ScalarDB they
share a partition keyed by orderId (to be fixed by `design-scalardb`). No repository exists for
OrderLine.

## Diagram

```mermaid
classDiagram
    class Order {
        <<aggregate root>>
        +OrderId id
        +CustomerId customerId
        +OrderStatus status
        +Money totalAmount
        +placeOrder(cartLines, checkoutSnapshot, customerId)
        +confirm()
        +cancel(reason)
        +ship()
        +deliver()
    }
    class OrderLine {
        <<entity>>
        +LineNo lineNo
        +ProductId productId
        +String productName
        +UnitPrice unitPrice
        +Quantity quantity
    }
    class Money {
        <<value object>>
        +amount
        +currency
    }
    class Quantity {
        <<value object>>
        +value
    }
    class UnitPrice {
        <<value object>>
        +Money price
    }
    class OrderStatus {
        <<value object>>
        PENDING
        CONFIRMED
        CANCELLED
        SHIPPED
        DELIVERED
    }
    Order "1" *-- "1..*" OrderLine : lines
    Order --> Money : totalAmount
    Order --> OrderStatus
    OrderLine --> UnitPrice
    OrderLine --> Quantity
    UnitPrice --> Money
```

## Lifecycle

The root has a lifecycle worth a state machine: five statuses with guarded transitions (BR-18) and
an unenforced guard today (DEBT-08). It is modeled as **STM-001** in
`reports/03_design/state-machines/state-machine-order.md`:
- PENDING is the initial state; CANCELLED and DELIVERED are terminal.
- The transitions are `confirm`, `cancel`, `ship` and `deliver`.
- The full state × event matrix is in that document. Its repeat cells are defaulted to `reject` — TBD (OQ-028).
- Transitions after CONFIRMED depend on OQ-006 (ship / deliver) and OQ-017 (cancellation after confirmation).

## Open Items

- **Consistency classes assumed `local`** for all five commands; the ownership of the checkout
  pipeline's two-aggregate writes was never asked — TBD (OQ-018), related OQ-002.
- **ship / deliver actor and scope** — TBD (OQ-006).
- **Cancellation after confirmation** (refund, stock return) — TBD (OQ-017).
- **Persisting cancelled orders** (today rolled back) — TBD (OQ-013). This model persists
  CANCELLED; the existing question decides whether that holds.
- **Currency** of Money — TBD (OQ-007).
- **Ubiquitous-language additions proposed** (rule 7): `OrderLine` (for T-24 "order line"),
  `UnitPrice` (T-25), `Quantity` and `Money` (named as gaps in the glossary and improvement plan Q5),
  `OrderStatus` (T-29), and the command names `confirm`, `cancel`, `ship`, `deliver` (status verbs
  of T-29 to T-32 and BR-18).
- Well-formedness checks 1–7: all pass. `aggregate_manifest.py` exits 0.
