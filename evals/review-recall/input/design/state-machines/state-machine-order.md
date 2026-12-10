---
title: "State Transition Model: Order"
schema_version: 1
phase: "Phase 3: Design"
skill: design-state-machine
generated_at: "2026-11-16T00:00:00Z"
aggregate: "Order"
state_machine: "STM-001"
mode: "auto"
input_files:
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/aggregates/aggregate-order.md
  - reports/03_design/bounded-contexts-redesign.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/data-model-analysis.md
  - reports/04_stories/domain-story-ordering.md
  - work/context.md
---

# State Transition Model: Order

## ELI5 — the short version

Think of an order as a parcel moving along a conveyor belt with five stations (an analogy):
waiting for payment, paid, cancelled, shipped and delivered. A parcel only moves forward to the
next station, and two stations, cancelled and delivered, are the end of the belt. This document
lists every station, who may push the parcel on, and what happens when someone pushes the wrong
button at the wrong station.

**What it means for you**
- An order cannot skip a step. It cannot be shipped before it is paid, and a cancelled order never comes back.
- Every wrong button press is answered with a clear "not allowed now" instead of silently changing the order.
- Every move is logged, so support can always answer "why is this order in this state?".
- Today a repeated message, such as a payment confirmation sent twice, is treated as an error. That is a default nobody has approved.
- An order whose checkout crashes halfway can stay "waiting for payment" indefinitely, because no clean-up rule exists yet.

**What you are asked to decide**
- OQ-028: whether a repeated message for a step already done is quietly accepted or reported as an error.
- OQ-030: whether orders stuck "waiting for payment" are cleaned up automatically, and after how long.
- OQ-006 and OQ-017: who ships orders, and whether a paid order may still be cancelled.

## Scope

**Aggregate:** Order (AGG-001), **bounded context:** BC-1 Ordering. **STM-001.**

This lifecycle governs the order status column (`orders.status`, `Order.OrderStatus`, T-29). The
status decides which of the Order's commands are legal: `confirm`, `cancel`, `ship` and `deliver`.
The model was derived in `--auto` mode from the aggregate manifest (INV-4 and its examples, the
command guards), the data model's status enumeration and the Ordering domain story. Nothing was
confirmed with a domain expert.

**Aggregates considered:**

| Aggregate | Modeled | Why |
|-----------|---------|-----|
| Order (AGG-001) | yes, STM-001 | Five persisted statuses, guarded commands (INV-4, BR-18), and an unenforced guard today (DEBT-08) |
| Payment (AGG-003) | yes, STM-002 (`state-machine-payment.md`) | Four persisted statuses, guarded commands (INV-1) |
| StockRecord (AGG-002) | **no** | The root has no status. Its reservations open and close, but they are removed when they close, and no input names a persisted reservation status. A Reservation machine (open, committed, released, expired) would need OQ-023 to add expiry. Auto mode does not invent the `ReservationExpired` state that machine would need |
| Product, Account, Customer | **no** | Not aggregates (OQ-021, OQ-022). `Product.active` is a flag that no code ever sets to false, not a guarded lifecycle |

**SHIPPED and DELIVERED** are modeled because they appear in the status enumeration (T-29) and in
INV-4. No code sets them today. Their actor and whether they stay in scope are TBD (OQ-006). If
OQ-006 removes them, CONFIRMED becomes terminal.

## States

| State | Invariant | Permits | Forbids | Kind |
|---|---|---|---|---|
| PENDING | order lines, unit prices and totalAmount fixed (INV-1..3); no successful charge recorded for the order yet; stock reservation may be open | confirm, cancel | ship, deliver | initial |
| CONFIRMED | charge succeeded (PaymentCharged); stock reservation committed or being committed by the checkout process; lines immutable | ship | confirm, cancel, deliver | normal |
| CANCELLED | order will never be paid or shipped; reservations released; no SUCCESS payment should exist for it (refund otherwise, OQ-017) | nothing (terminal) | confirm, cancel, ship, deliver | terminal |
| SHIPPED | order handed over for delivery; scope and actor TBD (OQ-006) | deliver | confirm, cancel, ship | normal |
| DELIVERED | order received by the customer; scope TBD (OQ-006) | nothing (terminal) | confirm, cancel, ship, deliver | terminal |

## Events

| Event | Source | Triggered by |
|---|---|---|
| placeOrder (creation) | command | Customer (POST /api/orders, customer id from the principal; naming TBD OQ-004) |
| confirm | event | Ordering checkout process, reacting to Payment's PaymentCharged |
| cancel | event | Ordering checkout process, reacting to an insufficient-stock rejection from Inventory or to PaymentFailed |
| ship | command | Administrator - TBD (OQ-006) |
| deliver | command | Administrator - TBD (OQ-006) |

`confirm` and `cancel` are commands on the aggregate, issued by the Ordering checkout process in
reaction to replies from Payment and Inventory. They are therefore listed with source `event`.

## Transitions

| # | From | Event | Guard | To | Actor | Effect | Consistency | Idempotency |
|---|---|---|---|---|---|---|---|---|
| — | `[*]` | placeOrder | cart has ≥ 1 line, every quantity > 0 (INV-2, BR-19), every product active in Catalog's checkout snapshot (BR-03); total computed by the root (INV-1) **else: creation rejected** (invalid-quantity / product-inactive / order-empty; no order created) | PENDING | Customer (TBD OQ-004) | build lines with UnitPrice snapshot, compute totalAmount; emit OrderPlaced after commit | local | reject *(assumed: no replay contract in the inputs, TBD (OQ-028))* |
| 1 | PENDING | confirm | none beyond the source state | CONFIRMED | Ordering checkout process (on PaymentCharged) | emit OrderConfirmed after commit; the checkout process then issues CommitReservation to Inventory (BR-09) | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |
| 2 | PENDING | cancel | none beyond the source state | CANCELLED | Ordering checkout process (on insufficient stock or PaymentFailed) | record the reason (insufficient stock / payment declined); emit OrderCancelled after commit; the checkout process issues ReleaseReservation | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |
| 3 | CONFIRMED | ship | none beyond the source state | SHIPPED | Administrator - TBD (OQ-006) | emit OrderShipped after commit | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |
| 4 | SHIPPED | deliver | none beyond the source state | DELIVERED | Administrator - TBD (OQ-006) | emit OrderDelivered after commit | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |

No transition carries a guard beyond its source state. The aggregate manifest's guards
("status is PENDING", "status is CONFIRMED", "status is SHIPPED") are the source states
themselves. Every other combination is decided in the matrix.

**Creation:** `placeOrder` has no `from` state. If its guard fails, no order exists; it never
produces a CANCELLED order. OrderId is generated, so a fresh placeOrder never reaches an existing
order. Only a redelivery of the same request can. No input defines a replay contract (there is no
`Idempotency-Key` on `POST /api/orders` yet), so the column is defaulted to `reject` (OQ-028).

## State x Event Matrix

| State \ Event | placeOrder | confirm | cancel | ship | deliver |
|---|---|---|---|---|---|
| PENDING | reject *(assumed)* | → CONFIRMED | → CANCELLED | reject | reject |
| CONFIRMED | reject *(assumed)* | reject *(assumed)* | reject | → SHIPPED | reject |
| CANCELLED | reject *(assumed)* | reject | reject *(assumed)* | reject | reject |
| SHIPPED | reject *(assumed)* | reject *(assumed)* | reject | reject *(assumed)* | → DELIVERED |
| DELIVERED | reject *(assumed)* | reject *(assumed)* | reject | reject *(assumed)* | reject *(assumed)* |

Legend: `→ State` allow · `reject` illegal · `ignore` idempotent no-op · `defer` queued ·
*(assumed)* = defaulted by `--auto`, never asked (OQ-028)

**Non-allow cells, with their response and origin** (`design-api` reads the response):

| State | Event | Verdict | Response / reason | Decided by |
|---|---|---|---|---|
| PENDING | placeOrder | reject | idempotency-key-reused (409): a placeOrder reaches an existing order only by redelivery of the same request; no replay contract in the inputs - assumed, TBD (OQ-028) | **assumed** (auto default) |
| CONFIRMED | placeOrder | reject | idempotency-key-reused (409): a placeOrder reaches an existing order only by redelivery of the same request; no replay contract in the inputs - assumed, TBD (OQ-028) | **assumed** (auto default) |
| CANCELLED | placeOrder | reject | idempotency-key-reused (409): a placeOrder reaches an existing order only by redelivery of the same request; no replay contract in the inputs - assumed, TBD (OQ-028) | **assumed** (auto default) |
| SHIPPED | placeOrder | reject | idempotency-key-reused (409): a placeOrder reaches an existing order only by redelivery of the same request; no replay contract in the inputs - assumed, TBD (OQ-028) | **assumed** (auto default) |
| DELIVERED | placeOrder | reject | idempotency-key-reused (409): a placeOrder reaches an existing order only by redelivery of the same request; no replay contract in the inputs - assumed, TBD (OQ-028) | **assumed** (auto default) |
| PENDING | ship | reject | illegal-status-transition (409) - PENDING -> SHIPPED (INV-4 example) | input (invariant, example or specification) |
| PENDING | deliver | reject | illegal-status-transition (409) (INV-4) | input (invariant, example or specification) |
| CONFIRMED | confirm | reject | illegal-status-transition (409) - repeat of an applied confirm; assumed, TBD (OQ-028) | **assumed** (auto default) |
| CONFIRMED | cancel | reject | illegal-status-transition (409) - cancellation after confirmation not designed (INV-4; TBD OQ-017) | input (invariant, example or specification) |
| CONFIRMED | deliver | reject | illegal-status-transition (409) (INV-4) | input (invariant, example or specification) |
| CANCELLED | confirm | reject | illegal-status-transition (409) - CANCELLED -> CONFIRMED (INV-4 example); a charge that succeeded meanwhile needs a refund (OQ-017, OQ-002) | input (invariant, example or specification) |
| CANCELLED | cancel | reject | illegal-status-transition (409) - repeat of an applied cancel; assumed, TBD (OQ-028) | **assumed** (auto default) |
| CANCELLED | ship | reject | illegal-status-transition (409) (INV-4) | input (invariant, example or specification) |
| CANCELLED | deliver | reject | illegal-status-transition (409) (INV-4) | input (invariant, example or specification) |
| SHIPPED | confirm | reject | illegal-status-transition (409) - late repeat of an applied confirm; assumed, TBD (OQ-028) | **assumed** (auto default) |
| SHIPPED | cancel | reject | illegal-status-transition (409) (INV-4; TBD OQ-017) | input (invariant, example or specification) |
| SHIPPED | ship | reject | illegal-status-transition (409) - repeat of an applied ship; assumed, TBD (OQ-028) | **assumed** (auto default) |
| DELIVERED | confirm | reject | illegal-status-transition (409) - late repeat of an applied confirm; assumed, TBD (OQ-028) | **assumed** (auto default) |
| DELIVERED | cancel | reject | illegal-status-transition (409) (INV-4) | input (invariant, example or specification) |
| DELIVERED | ship | reject | illegal-status-transition (409) - late repeat of an applied ship; assumed, TBD (OQ-028) | **assumed** (auto default) |
| DELIVERED | deliver | reject | illegal-status-transition (409) - repeat of an applied deliver; assumed, TBD (OQ-028) | **assumed** (auto default) |

The assumed cells follow one rule. Each one is an event that **has already been applied** on the
path into that state, such as a redelivered PaymentCharged that reaches a CONFIRMED order. Whether
such a repeat is an error or a no-op is the idempotency question this run did not ask
(OQ-028; the recommended answer is `ignore`). Cells where the event was never applied on the path
are decided by INV-4 ("status changes only along …") or by its examples, and are not assumed.

## Diagram

```mermaid
stateDiagram-v2
    [*] --> PENDING: placeOrder [cart valid, products active]
    PENDING --> CONFIRMED: confirm
    PENDING --> CANCELLED: cancel
    CONFIRMED --> SHIPPED: ship
    SHIPPED --> DELIVERED: deliver
    CANCELLED --> [*]
    DELIVERED --> [*]
```

## Concurrency and Consistency

| Contention | Who vs. who | Winner | What the loser does |
|------------|-------------|--------|---------------------|
| confirm vs. cancel on one PENDING order | Checkout process on PaymentCharged vs. checkout process on PaymentFailed or insufficient stock (possible under retry or redelivery, or a crashed checkout resumed) | First commit (OCC on the order record) | Re-reads the order and re-evaluates. A losing `confirm` hits CANCELLED x confirm = reject, while the card was charged. The checkout process must then refund (`refundPayment`); the trigger is TBD (OQ-017, OQ-002). A losing `cancel` hits CONFIRMED x cancel = reject, and the order stays paid |
| confirm vs. confirm (redelivered PaymentCharged) | Two deliveries of the same reply | First commit | Re-reads and hits CONFIRMED x confirm = reject *(assumed)*; `ignore` is recommended (OQ-028) |
| ship vs. ship, deliver vs. deliver | Two administrators (actor TBD OQ-006) | First commit | Re-reads and gets the assumed reject (409) for the repeat |
| ship vs. a cancellation after confirmation | Administrator vs. Customer or Administrator | n/a today | CONFIRMED x cancel is reject until OQ-017 is answered. If cancellation after confirmation is added, this pair needs a row: first commit wins, and the loser re-evaluates |

**Consistency classes.** No `reports/03_design/scalardb-transaction.md` exists. Every transition
carries the aggregate manifest's class `local`: it writes the Order record and its lines only (one
OCC scope, keyed by orderId). This is **assumed** and rests on the unanswered OQ-018 (and OQ-002).
There is no disagreement with a transaction design to record, because none exists yet;
`design-scalardb` fixes the class through its TX- entries.

**If OQ-018 chooses a saga** (the recommended option), the checkout pipeline is
`placeOrder` → `reserveStock` (StockRecord) → `chargePayment` / `approveCharge` (Payment) →
`confirm` → `commitReservation`. Its compensations are real transitions into real states:
- **Insufficient stock or a declined charge:** `cancel` moves the order PENDING → CANCELLED, and `releaseReservation` releases the stock.
- **A charge that succeeded for an order already CANCELLED:** `refundPayment` moves the Payment SUCCESS → REFUNDED.

None of them returns the order to an earlier status.

**Indeterminate commit.** If a transition's commit raises `UnknownTransactionStatusException`, the
caller re-reads the order by orderId before retrying.
- If the status already equals the transition's target, the transition committed. The caller treats it as done and emits nothing a second time.
- If the status is still the source state, the caller retries the transition with its guard re-evaluated.
- Any other status means a competing transition won (see the table above).

## Time-Driven Transitions

None are modeled. No input names a deadline for a PENDING order. An order can still be stranded
in PENDING if the checkout process dies between `placeOrder` and `confirm` / `cancel`, or if the
provider never answers, which leaves the Payment PENDING. Its stock reservation then stays held too
(OQ-023). Whether a scheduled sweeper resolves stale PENDING orders, after how long and into which
state is TBD (OQ-030). Until it is answered, no `timeout` event exists in this machine.

## Persistence

- **State column:** `orders.status`, stored as the state name verbatim (PENDING, CONFIRMED,
  CANCELLED, SHIPPED, DELIVERED), NOT NULL. This closes the nullable-status gap in the data model.
  The permitted values are checked in the aggregate. The column is part of the Order's OCC scope:
  order plus lines, one partition keyed by orderId (fixed by `design-scalardb`).
- **Transition history:** **recorded**, in an append-only `order_status_history`
  (orderId, from, to, event, actor, reason, occurredAt, correlationId). The transitions move money
  and goods, and support must answer "why was this order cancelled?". Rule §6 therefore makes the
  history mandatory.
- **CANCELLED is persisted.** Today a cancelled order is rolled back and lost. Whether it must be
  kept is TBD (OQ-013); this model keeps it.

## Open Items

- **Defaulted matrix cells** (12, marked *assumed*): the whole `placeOrder` column, CONFIRMED / SHIPPED / DELIVERED x confirm, CANCELLED x cancel, SHIPPED / DELIVERED x ship and DELIVERED x deliver — TBD (OQ-028).
- **Transition idempotency defaulted to `reject`** for `confirm`, `cancel`, `ship` and `deliver` (redelivery of the same request) — TBD (OQ-028).
- **Consistency classes assumed `local`** for every transition — TBD (OQ-018), related OQ-002.
- **No time-driven transition** for a stranded PENDING order — TBD (OQ-030).
- **ship / deliver actor and scope** — TBD (OQ-006).
- **Cancellation after confirmation** (CONFIRMED x cancel = reject meanwhile) — TBD (OQ-017).
- **Persisting cancelled orders** — TBD (OQ-013).
- **Ubiquitous-language additions proposed** (rule 7): the event names `confirm`, `cancel`, `ship` and `deliver` (status verbs of T-29 to T-32 and BR-18) and `placeOrder` (T-27 "Place order"). `design-aggregate` already proposed them. The state names are T-29's values verbatim.
- **StockRecord not modeled.** Re-run this skill with `--aggregate=StockRecord` once OQ-023 is answered.
- **Well-formedness checks 1–7:** all pass. `state_machine_manifest.py` exits 0.
