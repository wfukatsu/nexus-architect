---
id: ADR-012
title: "Checkout uses ScalarDB shared-cluster one-phase commit (Microservice Transaction API) in two global transactions around the external charge"
status: proposed
skill: design-microservices
decided_at: "2026-11-16"
upstream: [ADR-001, ADR-006, ADR-011, AGG-001, AGG-002, AGG-003, "reports/before/ec-monolith/issues-and-debt.md", "reports/03_design/context-map.md#cross-context-consistency-hotspot", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural"]
supersedes: []
deciders: ["architect", "business owner"]
evidence: ["OQ-002", "OQ-013", "OQ-017", "OQ-018", "OQ-019", "OQ-020", "OQ-023", "OQ-026", "reports/03_design/aggregates/aggregate-order.md", "reports/03_design/aggregates/aggregate-stock-record.md", "reports/03_design/aggregates/aggregate-payment.md"]
schema_version: 2
---

## Context

Today `OrderService.placeOrder` reserves stock, charges the card, writes the payment, confirms the order and commits the reservation in one JPA transaction on one MySQL schema (DEBT-02); a declined charge rolls everything back and loses the attempt (OQ-013). Once ADR-011 puts Order, StockRecord and Payment in three services, that atomicity disappears unless a cross-service mechanism replaces it. OQ-002 (atomic vs. compensated) and OQ-018 … OQ-020 (consistency class per aggregate command) are unasked; design-aggregate defaulted every command to "local". ScalarDB is enabled for this project, but no edition or version is pinned (OQ-026). The payment provider's charge is an external call and can never sit inside a database transaction, whichever mechanism is chosen.

## Decision

We will run checkout as two ScalarDB global transactions in the **shared-cluster pattern** (option 1 of the ScalarDB cross-service rules): every service connects to one ScalarDB Cluster instance and uses the Microservice Transaction API with `scalar.db.cluster.client.transaction_coordinator.enabled=false`; `order-service` begins and commits, `inventory-service` and `payment-service` join as branches.

1. **TX-A, reserve** (global, atomic): `placeOrder` (Order `PENDING` with the price snapshot), `reserveStock` on every line's StockRecord, `chargePayment` (Payment `PENDING`, keyed by `orderId`). Any insufficient stock rolls back the whole transaction.
2. **Charge** (outside any transaction): `payment-service` calls the provider through its anti-corruption layer with idempotency key = `orderId` (ADR-009).
3. **TX-B, settle** (global, atomic): on approval — `approveCharge` (Payment `SUCCESS`), Order `confirm`, `commitReservation` on every line, outbox row `OrderConfirmed`; on decline — `declineCharge` (Payment `FAILED`), Order `cancel`, `releaseReservation` on every line (failed attempt and cancelled order persist, the recommended answer to OQ-013).
4. **Recovery**: a reconciler in `payment-service` finds Payments still `PENDING` after a hold time, asks the provider for the charge status by idempotency key, and drives TX-B; a TX-B conflict is retried as a whole (all branches restart). A refund is issued only when an approved charge cannot be settled (e.g. the order was cancelled by reservation expiry, OQ-023).

The same shared-cluster mechanism serves cancel-after-confirmation (OQ-017): one global transaction cancels the Order from CONFIRMED and returns stock, followed by the provider refund and a local `refundPayment` (SUCCESS → REFUNDED). Status is `proposed`: OQ-002 (atomic vs. compensated) and OQ-026 (ScalarDB Cluster 3.19+ available) promote it; if OQ-026 answers "no Cluster", this record is superseded by the ScalarDB Saga alternative below.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Separated clusters + Transaction Coordinator (Microservice Transaction API, option 2) | Same application code, but adds a Coordinator node and three Cluster instances; no resource-isolation or per-team-administration requirement exists. Remains a configuration-only change later |
| Application-driven 2PC (`TwoPhaseCommitTransactionManager`) | Deprecated as of ScalarDB 3.19 and absent from Core 3.20.0; allowed only as an ADR-recorded deviation, and nothing forces it |
| ScalarDB Saga (3.20 GA) / choreographed saga with compensations (OQ-018 … OQ-020 recommended defaults) | Viable if OQ-002 accepts eventual consistency or no Cluster is available; it trades atomic reserve / settle for compensations (release, refund) and visible intermediate states, while ScalarDB already gives atomicity across the three namespaces at lower design cost. Kept as the documented fallback |
| One global transaction including the provider charge | Impossible: an external HTTP call cannot be rolled back; a timeout would hold reservations and OCC read sets open for the provider's latency |
| Keep Order, StockRecord and Payment in one service (no distributed transaction) | Rejected by ADR-011's granularity decision |

## Consequences

Easier: no stock is ever reserved without an order, no order is confirmed without a committed reservation and a recorded payment; no compensation logic for database writes. Harder: requires ScalarDB Cluster (Enterprise) on 3.19+ — the Microservice Transaction API is CRUD-only on 3.19 and gains SQL on 3.20, and Core's `getGlobalTransactionManager()` throws; every branch must end exactly once and a retry restarts all branches; hot products contend under OCC (design-scalardb partitions StockRecord per product). design-scalardb writes the TX-A / TX-B / cancel transaction designs and the reconciler's table; design-api carries `orderId` as the idempotency key of `ChargePayment`.

This contradicts documents owned by other skills, which are not edited here: `aggregate-order.md`, `aggregate-stock-record.md` and `aggregate-payment.md` (design-aggregate) mark the confirm / cancel / commitReservation / releaseReservation / approveCharge / declineCharge commands' consistency as "assumed local"; under this record they are distributed (owner: Ordering). The state-machine documents (design-state-machine, running concurrently) should take the same consistency class. The CONFIRMED → CANCELLED transition and a stock-return command on StockRecord are not in the aggregate model; they are new, conditional on OQ-017, for design-aggregate / design-state-machine to add. All of these are review-consistency findings and a re-run of the owning skill once OQ-002 / OQ-018 … OQ-020 are answered.
