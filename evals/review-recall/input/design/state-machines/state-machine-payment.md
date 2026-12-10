---
title: "State Transition Model: Payment"
schema_version: 1
phase: "Phase 3: Design"
skill: design-state-machine
generated_at: "2026-11-16T00:00:00Z"
aggregate: "Payment"
state_machine: "STM-002"
mode: "auto"
input_files:
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/aggregates/aggregate-payment.md
  - reports/03_design/bounded-contexts-redesign.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/data-model-analysis.md
  - reports/04_stories/domain-story-payment.md
  - work/context.md
---

# State Transition Model: Payment

## ELI5 — the short version

Think of a payment as a slip at the cashier's desk with four stamps (an analogy): "waiting for the
card company", "paid", "declined" and "refunded". A slip is created as "waiting" before the card
company is asked. It then becomes "paid" or "declined", and only a paid slip can be refunded. This
document lists which stamp may follow which, and what the desk does when a stamp arrives that does
not fit.

**What it means for you**
- Asking twice to charge the same order never charges the customer twice. The desk returns the existing slip.
- A declined slip can never become paid later. If the card company says "approved" after it said "declined", staff are alerted to sort out the money.
- Only a paid slip can be refunded, and only once.
- Today a duplicate message from the card company is treated as an error. That is a default nobody has approved.
- If the card company never answers, the slip stays "waiting" until someone retries. No automatic clean-up exists yet.

**What you are asked to decide**
- OQ-029: whether duplicate messages from the card company, or a repeated refund request, are quietly accepted or reported as errors.
- OQ-030: whether slips stuck "waiting" are resolved automatically.
- OQ-024 and OQ-013: one slip per attempt or one per order, and whether declined slips are kept.

## Scope

**Aggregate:** Payment (AGG-003), **bounded context:** BC-4 Payment. **STM-002.**

This lifecycle governs the payment status column (`payments.status`, `Payment.PaymentStatus`,
T-36). It decides whether a provider reply or a refund is legal. The model was derived in `--auto`
mode from the aggregate manifest (INV-1 and its examples, the `chargePayment` idempotency guard,
`HasPaymentForOrder`), the data model and the Payment domain story. Nothing was confirmed with a
domain expert.

Order is modeled as STM-001 (`state-machine-order.md`). StockRecord is not modeled, because its
root has no status and reservations are removed when they close (OQ-023). The aggregate list and
the reasons are in the Order document's Scope.

This is a **create-then-confirm factory** (rules §2). `chargePayment` creates the payment PENDING
before the provider call. The provider's answer settles it as a separate event: `approveCharge` or
`declineCharge`, as proposed by `design-aggregate` and the ubiquitous language.

## States

| State | Invariant | Permits | Forbids | Kind |
|---|---|---|---|---|
| PENDING | payment recorded with amount and cardLastFour only (INV-2); charge request sent or about to be sent to the provider; outcome unknown | approveCharge, declineCharge | refundPayment | initial |
| SUCCESS | provider approved the charge; money taken; at most one SUCCESS payment per order (HasPaymentForOrder, OQ-024) | refundPayment | approveCharge, declineCharge | normal |
| FAILED | provider declined the charge; no money taken; kept as a record of the attempt (TBD OQ-013) | nothing (terminal) | approveCharge, declineCharge, refundPayment | terminal |
| REFUNDED | the full charged amount was returned through the provider (no partial refunds, S-07) | nothing (terminal) | approveCharge, declineCharge, refundPayment | terminal |

## Events

| Event | Source | Triggered by |
|---|---|---|
| chargePayment (creation) | command | Ordering (ChargePayment, idempotency key = orderId) |
| approveCharge | event | Payment gateway - provider approval through the anti-corruption layer (ADR-009) |
| declineCharge | event | Payment gateway - provider decline through the anti-corruption layer (ADR-009) |
| refundPayment | command | Ordering (RefundPayment; trigger TBD OQ-017, OQ-002) |

## Transitions

| # | From | Event | Guard | To | Actor | Effect | Consistency | Idempotency |
|---|---|---|---|---|---|---|---|---|
| — | `[*]` | chargePayment | not HasPaymentForOrder(orderId) and amount > 0 and cardLastFour is exactly 4 digits (INV-2) **else:** an existing PENDING/SUCCESS payment for the order is returned unchanged (idempotent charge); amount ≤ 0 or bad card digits → creation rejected (invalid-amount / invalid-card-last-four) | PENDING | Ordering (ChargePayment, key = orderId) | create the payment before the provider call, then send the charge request through the gateway | local | ignore (same orderId key returns the original payment — input) |
| 1 | PENDING | approveCharge | none beyond the source state | SUCCESS | Payment gateway (ACL, ADR-009) | emit PaymentCharged after commit (Ordering reacts with Order.confirm) | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |
| 2 | PENDING | declineCharge | none beyond the source state | FAILED | Payment gateway (ACL, ADR-009) | record the decline reason; emit PaymentFailed after commit (Ordering reacts with Order.cancel) | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |
| 3 | SUCCESS | refundPayment | none beyond the source state | REFUNDED | Ordering (RefundPayment; trigger TBD OQ-017, OQ-002) | refund the full amount through the provider; emit PaymentRefunded after commit | local — assumed (see Concurrency) | reject *(assumed, redelivery of the same request)* |

**Creation column: business-keyed.** A payment is found by its orderId. Through the idempotency
key, a fresh `chargePayment` for the same order can reach an existing payment. The whole column is
`ignore`, decided by the input: the manifest's guard says "otherwise the existing payment is
returned (idempotent charge)", and story step 2 says the same. On FAILED and REFUNDED the existing
payment is untouched, because `HasPaymentForOrder` counts only PENDING and SUCCESS. The request
creates a new Payment (one per attempt) — TBD (OQ-024).

## State x Event Matrix

| State \ Event | chargePayment | approveCharge | declineCharge | refundPayment |
|---|---|---|---|---|
| PENDING | ignore | → SUCCESS | → FAILED | reject |
| SUCCESS | ignore | reject *(assumed)* | reject | → REFUNDED |
| FAILED | ignore | reject | reject *(assumed)* | reject |
| REFUNDED | ignore | reject *(assumed)* | reject | reject *(assumed)* |

Legend: `→ State` allow · `reject` illegal · `ignore` idempotent no-op · `defer` queued ·
*(assumed)* = defaulted by `--auto`, never asked (OQ-029)

**Non-allow cells, with their response and origin** (`design-api` reads the response):

| State | Event | Verdict | Response / reason | Decided by |
|---|---|---|---|---|
| PENDING | chargePayment | ignore | idempotent charge: the existing PENDING payment is returned unchanged (HasPaymentForOrder; payment story steps 2 and 'provider unavailable') | input (invariant, example or specification) |
| SUCCESS | chargePayment | ignore | idempotent charge: the existing SUCCESS payment is returned; the card is not charged again (HasPaymentForOrder; story step 2) | input (invariant, example or specification) |
| FAILED | chargePayment | ignore | this FAILED payment is left unchanged; HasPaymentForOrder does not count FAILED, so the request creates a new Payment for the order (one per attempt, TBD OQ-024) | input (invariant, example or specification) |
| REFUNDED | chargePayment | ignore | this REFUNDED payment is left unchanged; HasPaymentForOrder does not count REFUNDED, so the request creates a new Payment (TBD OQ-024; see Open Items) | input (invariant, example or specification) |
| PENDING | refundPayment | reject | illegal-status-transition (409) - nothing charged yet (INV-1) | input (invariant, example or specification) |
| SUCCESS | approveCharge | reject | illegal-status-transition (409) - repeat of an applied approval (duplicate provider reply); assumed, TBD (OQ-029) | **assumed** (auto default) |
| SUCCESS | declineCharge | reject | internal-error (500) plus alert - SUCCESS -> FAILED is illegal (INV-1 example, late provider reply); a protocol anomaly, reconciled with the provider, not a business 409 | input (invariant, example or specification) |
| FAILED | approveCharge | reject | internal-error (500) plus alert - FAILED -> SUCCESS is illegal (INV-1); money may have been taken, so reconcile with the provider (refund) rather than invite a client retry | input (invariant, example or specification) |
| FAILED | declineCharge | reject | illegal-status-transition (409) - repeat of an applied decline (duplicate provider reply); assumed, TBD (OQ-029) | **assumed** (auto default) |
| FAILED | refundPayment | reject | illegal-status-transition (409) - FAILED -> REFUNDED (INV-1 example) | input (invariant, example or specification) |
| REFUNDED | approveCharge | reject | illegal-status-transition (409) - late repeat of an applied approval; assumed, TBD (OQ-029) | **assumed** (auto default) |
| REFUNDED | declineCharge | reject | internal-error (500) plus alert - REFUNDED -> FAILED is illegal (INV-1); protocol anomaly | input (invariant, example or specification) |
| REFUNDED | refundPayment | reject | illegal-status-transition (409) - repeat of an applied refund; assumed, TBD (OQ-029) | **assumed** (auto default) |

The assumed cells are each a **repeat of an event already applied** on the path into the state:
a duplicate provider reply or a repeated refund. Whether such a repeat is an error or a no-op was
never asked (OQ-029; the recommended answer is `ignore`). Cells where a provider reply
**contradicts** the recorded outcome (approve after decline, decline after approve or after a
refund) are decided by INV-1. They are protocol anomalies, not business rejections: the response
is 500 `internal-error` plus an alert for reconciliation with the provider, never a 409 that the
client is invited to retry.

## Diagram

```mermaid
stateDiagram-v2
    [*] --> PENDING: chargePayment [no PENDING or SUCCESS payment for the order]
    PENDING --> SUCCESS: approveCharge
    PENDING --> FAILED: declineCharge
    SUCCESS --> REFUNDED: refundPayment
    FAILED --> [*]
    REFUNDED --> [*]
```

## Concurrency and Consistency

| Contention | Who vs. who | Winner | What the loser does |
|------------|-------------|--------|---------------------|
| approveCharge vs. declineCharge on one PENDING payment | Two provider replies (a retry's reply vs. the original, or a webhook vs. a polled status) | First commit (OCC on the payment record) | Re-reads the payment. A contradicting outcome is the anomaly cell: 500 plus an alert, then reconciliation with the provider |
| approveCharge vs. approveCharge (duplicate webhook) | Gateway adapter delivering one reply twice | First commit | Re-reads and hits SUCCESS x approveCharge = reject *(assumed)*; `ignore` is recommended (OQ-029) |
| chargePayment retry vs. approveCharge | Ordering retrying after a provider timeout vs. the late provider reply | Both succeed; they do not conflict on a write | The retry finds the PENDING (or SUCCESS) payment and returns it (`ignore`). The provider call is repeated with the same orderId key, so it does not charge twice |
| chargePayment vs. chargePayment for one order, no payment yet | Two concurrent checkouts of one order | First commit of the uniqueness record for (orderId, open payment) | The loser re-reads and returns the existing payment. This needs the uniqueness rule in storage that the aggregate document names: `payments.order_id` is not unique today (OQ-024) |
| refundPayment vs. refundPayment | Two refund requests (cancellation and checkout compensation) | First commit | Re-reads and hits REFUNDED x refundPayment = reject *(assumed)* (OQ-029) |

**Consistency classes.** No `scalardb-transaction.md` exists. Every transition is `local`: it
writes one Payment record. This is **assumed**, taken from the aggregate manifest, and rests on the
unanswered OQ-020 (and OQ-002). The Order's reaction (`confirm` on PaymentCharged, `cancel` on
PaymentFailed) is a separate transition on STM-001. If OQ-020 chooses a saga, `refundPayment`
(SUCCESS → REFUNDED) is the compensation for a charge whose order could not be confirmed. Its
target, REFUNDED, is a real state, not a return to PENDING.

**The external call is outside the transaction.** `chargePayment` commits PENDING first. The
provider call follows, and its answer arrives as a new transaction (`approveCharge` /
`declineCharge`) whose guard (status is PENDING) is re-read inside that transaction. Refund calls
the provider from SUCCESS, and the provider must accept the orderId (or paymentId) as its
idempotency key, so that a retried refund does not pay out twice.

**Indeterminate commit.** If `UnknownTransactionStatusException` is raised, the caller re-reads
the payment (by orderId for a charge, by paymentId otherwise) before retrying.
- If the status equals the target, the transition committed.
- If the status is still PENDING (or SUCCESS for a refund), the caller retries with the guard re-evaluated.

The provider's answer is never discarded. If it cannot be recorded, the payment stays PENDING and
is resolved by a retry with the same key, as the story's "provider unavailable" scenario says.

## Time-Driven Transitions

None are modeled. The Payment story states that a provider timeout leaves the payment PENDING and
that "retrying with the same idempotency key (order id) resolves it". It names no deadline and no
sweeper. Whether a scheduled sweeper re-queries the provider for payments that have been PENDING
too long, and after how long, is TBD (OQ-030). Until then, nothing but an Ordering retry moves a
stale PENDING payment.

## Persistence

- **State column:** `payments.status`, stored as the state name verbatim (PENDING, SUCCESS,
  FAILED, REFUNDED), NOT NULL. The permitted values are checked in the aggregate. The column is the
  payment's whole OCC scope (one record). Whether the partition key is paymentId or orderId follows
  OQ-024.
- **Transition history:** **recorded**, in an append-only `payment_status_history`
  (paymentId, orderId, from, to, event, actor, providerReference, reason, occurredAt,
  correlationId). The transitions move money and an auditor will ask, so rule §6 makes the history
  mandatory. It is also the evidence needed to reconcile an anomaly cell with the provider.
- **FAILED is persisted.** Today a failed attempt is never written. Whether it must be kept is TBD
  (OQ-013). If the answer is "no", `declineCharge` would remove the PENDING record instead, and
  FAILED would leave this machine.

## Open Items

- **Defaulted matrix cells** (4, marked *assumed*): SUCCESS x approveCharge, FAILED x declineCharge, REFUNDED x approveCharge and REFUNDED x refundPayment — TBD (OQ-029).
- **Transition idempotency defaulted to `reject`** for `approveCharge`, `declineCharge` and `refundPayment` (redelivery of the same request) — TBD (OQ-029).
- **Consistency classes assumed `local`** — TBD (OQ-020), related OQ-002.
- **No time-driven transition** for a stale PENDING payment — TBD (OQ-030).
- **REFUNDED x chargePayment:** under `HasPaymentForOrder` as written, a new charge for an order whose payment was refunded creates a new Payment. The input decides it, but it is probably unintended. The order is CANCELLED by then, and Ordering would not charge again. Raise it with OQ-024.
- **One Payment per attempt or per order** — TBD (OQ-024). **Persisting failed attempts** — TBD (OQ-013). **Refund trigger** — TBD (OQ-017).
- **Ubiquitous-language additions proposed** (rule 7): the event names `chargePayment`, `approveCharge`, `declineCharge` and `refundPayment`. `design-aggregate` already proposed them (T-35 Charge, T-39 Refund). The state names are T-36's values verbatim.
- **Well-formedness checks 1–7:** all pass. `state_machine_manifest.py` exits 0.
