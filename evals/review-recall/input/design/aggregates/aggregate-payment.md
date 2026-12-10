---
title: "Aggregate: Payment"
schema_version: 1
phase: "Phase 3: Design"
skill: design-aggregate
generated_at: "2026-11-16T00:00:00Z"
aggregate: "Payment"
mode: "auto"
input_files:
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/context-map.md
  - reports/03_design/adr/adr-001-payment-owns-payment-record.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/domain-code-mapping.md
  - reports/01_analysis/data-model-analysis.md
  - reports/04_stories/domain-story-payment.md
  - work/context.md
---

## ELI5 — the short version

Think of a payment as one slip in the cashier's drawer (an analogy). It records one attempt to take
money for an order. The slip starts as "waiting for the card company". It then becomes "paid" or
"declined", and a paid slip can later become "refunded". The slip keeps only the last four digits
of the card.

**What it means for you**
- Asking twice to charge the same order does not charge the customer twice.
- A declined slip can never later turn into "paid", and only a paid slip can be refunded.
- Full card numbers are never stored, which lowers the risk if records leak.
- The payment desk keeps its own slips. Checkout no longer writes them for it.

**What you are asked to decide**
- OQ-020: whether a payment result is saved on its own and the order reacts afterwards, or both
  must be saved together.
- OQ-024: whether one order may have several payment slips (one per attempt) or exactly one.
- OQ-013: whether declined attempts are kept at all.

## Scope

**Bounded context:** BC-4 Payment (Supporting policy + Generic gateway). **AGG-003.**

A Payment is the record of one charge attempt for an order: the amount charged, the payment status
and the card's last four digits. Payment owns this record (ADR-001). Today `OrderService` writes it,
and only for successful charges. The provider is reached only through the gateway adapter behind
an anti-corruption layer (ADR-009).

**Candidates considered and deliberately not made aggregates in BC-4:**

| Candidate | What it is instead | Why |
|-----------|--------------------|-----|
| Payment gateway (T-38) | An adapter (port) behind the anti-corruption layer, not a domain object | External system (ADR-009) |
| Refund (T-39) | A transition of Payment (SUCCESS → REFUNDED) | A full refund only, since the amount charged equals the order total (S-07). A separate Refund entity would be needed only for partial refunds, which no input names |

## Boundary

| Member | Kind | Identity / Validation | Notes |
|--------|------|-----------------------|-------|
| Payment | root | PaymentId | Outsiders read it by orderId (`GetPaymentForOrder`) |
| Money | value object | amount >= 0; currency TBD (OQ-007) | Payment's own value type (ADR-010) |
| CardLastFour | value object | exactly 4 digits (BR-10) | Spelled `cardLastFour` throughout (S-06) |
| PaymentStatus | value object | PENDING, SUCCESS, FAILED, REFUNDED | |
| orderId | reference → Order | ID only; the idempotency key of the charge | `payments.order_id` is not unique today (OQ-024) |

## Invariants

| ID | Invariant | Violated by | Enforced |
|----|-----------|-------------|----------|
| INV-1 | status changes only PENDING → SUCCESS, PENDING → FAILED or SUCCESS → REFUNDED; FAILED and REFUNDED are terminal | approveCharge, declineCharge, refundPayment | In the root, inside each command's transaction |
| INV-2 | The only card data a payment holds is cardLastFour, exactly four digits. A full card number is never stored (BR-10, SEC-05) | chargePayment | In the factory, through the `CardLastFour` value object. The full number goes to the gateway only |

Recorded but **not** an invariant of this aggregate:

- **One successful charge per order (idempotent charge).** It spans Payment instances (today
  several rows per order are possible, and OQ-013 may keep failed attempts). It is enforced by
  the `HasPaymentForOrder` specification, the orderId idempotency key and a uniqueness rule in
  storage. Making it an invariant would require one Payment per order — TBD (OQ-024).
- **BR-11 (cards starting `4242` are approved)** is the behaviour of a test double of the
  gateway, not a business rule (redesign BC-4).

### Examples

| Invariant | Kind | Given | When | Then |
|-----------|------|-------|------|------|
| INV-1 | positive | payment 501 PENDING for order 1001, amount 182580 | approveCharge (provider approved) | payment 501 SUCCESS; PaymentCharged |
| INV-1 | negative | payment 502 FAILED for order 1002 | refundPayment | rejected: illegal-status-transition (FAILED → REFUNDED) |
| INV-1 | negative | payment 503 SUCCESS | declineCharge (late provider reply) | rejected: illegal-status-transition (SUCCESS → FAILED) |
| INV-2 | positive | card number 4242424242424242 | chargePayment(order 1001, 182580, card) | payment PENDING with cardLastFour 4242; the full number goes to the gateway only |
| INV-2 | negative | card data reduced to `42` | chargePayment(order 1006, 2980, cardLastFour 42) | rejected: invalid-card-last-four |

## Commands and Events

| Command | Creation | Actor | Guard | Preserves | Emits | Consistency |
|---------|----------|-------|-------|-----------|-------|-------------|
| chargePayment | yes (factory: orderId, amount, card data) | Ordering (ChargePayment, idempotency key = orderId) | not HasPaymentForOrder(orderId), otherwise the existing payment is returned; amount > 0 | INV-2 | none | local — **assumed** (OQ-020) |
| approveCharge | | Payment gateway (provider response via ACL, ADR-009) | status is PENDING | INV-1 | PaymentCharged | local — **assumed** (OQ-020) |
| declineCharge | | Payment gateway (provider response via ACL, ADR-009) | status is PENDING | INV-1 | PaymentFailed | local — **assumed** (OQ-020) |
| refundPayment | | Ordering (RefundPayment; trigger TBD (OQ-017, OQ-002)) | status is SUCCESS | INV-1 | PaymentRefunded | local — **assumed** (OQ-020) |

**Factory.** `chargePayment` creates the payment in PENDING before the provider is called, as the
Payment domain story states (step 3). It keeps only the last four digits. Two things must already
hold at birth: an orderId with no earlier PENDING or SUCCESS payment, and an amount > 0. If an
earlier payment exists, the command returns it unchanged (idempotent charge, story step 2). The
provider's answer arrives as `approveCharge` or `declineCharge`. These are split from the creation
command because the creation transaction commits before the external call. A provider timeout
leaves the payment PENDING, and a retry with the same idempotency key resolves it (story, provider
unavailable).

**Consistency classes — assumed.** No `scalardb-transaction.md` exists. Every command writes one
Payment and defaults to `local`. The order's reaction (`Order.confirm` on PaymentCharged,
`Order.cancel` on PaymentFailed) is a separate command on another aggregate. No `also_writes` is
declared. Whether the charge result and the order status must commit together is TBD (OQ-020,
OQ-002).

**Event payloads** (IDs and values only). All three are replies to commands Ordering issued, so the
catalog marks them `internal`. They become `published` only if OQ-002 chooses asynchronous
choreography.

| Event | Payload |
|-------|---------|
| PaymentCharged | paymentId, orderId, amount, chargedAt |
| PaymentFailed | paymentId, orderId, amount, reason, failedAt |
| PaymentRefunded | paymentId, orderId, amount, refundedAt |

`PaymentFailed` presumes failed attempts are kept (FAILED persisted). If OQ-013 answers "no",
`declineCharge` would remove the PENDING record rather than move it to FAILED. The event would
then be a reply only.

## Specifications

| Specification | Predicate | Used by |
|---------------|-----------|---------|
| HasPaymentForOrder | a Payment with status PENDING or SUCCESS exists for the orderId — TBD (OQ-024) | chargePayment guard (idempotent charge), GetPaymentForOrder query |

## Repository

`PaymentRepository`: lookups `byId` and `byOrderId`. The `byOrderId` lookup needs the index that is
missing today (data-model analysis). It loads the whole aggregate (a single record) and reads with
the transaction's consistency. Under ScalarDB it is one OCC scope per payment. Whether the
partition key is paymentId or orderId follows OQ-024.

## Diagram

```mermaid
classDiagram
    class Payment {
        <<aggregate root>>
        +PaymentId id
        +OrderId orderId
        +Money amount
        +PaymentStatus status
        +CardLastFour cardLastFour
        +chargePayment(orderId, amount, card)
        +approveCharge()
        +declineCharge(reason)
        +refundPayment()
    }
    class Money {
        <<value object>>
        +amount
        +currency
    }
    class CardLastFour {
        <<value object>>
        +digits
    }
    class PaymentStatus {
        <<value object>>
        PENDING
        SUCCESS
        FAILED
        REFUNDED
    }
    Payment --> Money : amount
    Payment --> CardLastFour
    Payment --> PaymentStatus
```

## Lifecycle

The root has a lifecycle worth a state machine (four statuses, guarded transitions, INV-1). Today
only SUCCESS is ever written. It is modeled as **STM-002** in
`reports/03_design/state-machines/state-machine-payment.md`:
- PENDING is the initial state; FAILED and REFUNDED are terminal.
- The transitions are `approveCharge`, `declineCharge` and `refundPayment`.
- The creation column is `ignore`, because of the idempotent charge.
- Duplicate provider replies are defaulted to `reject` — TBD (OQ-029).

## Open Items

- **Consistency classes assumed `local`.** The ownership of the charge-plus-order-status write was
  never asked — TBD (OQ-020), related OQ-002.
- **One Payment per attempt versus one per order** — TBD (OQ-024).
- **Persisting failed attempts** — TBD (OQ-013).
- **Refund trigger** (cancellation after confirmation or checkout compensation) — TBD (OQ-017, OQ-002).
- **Currency** — TBD (OQ-007).
- **Ubiquitous-language additions proposed** (rule 7): `approveCharge` and `declineCharge` (the
  provider's "approved / declined" answer to a charge, T-35), `chargePayment`, `refundPayment`
  (BC-4 canvas commands), `CardLastFour` (T-37), `PaymentStatus` (T-36), `Money`.
- Well-formedness checks 1–7: all pass. `aggregate_manifest.py` exits 0.
