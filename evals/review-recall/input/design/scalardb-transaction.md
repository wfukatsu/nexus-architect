---
title: "ScalarDB Transaction Design — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-scalardb
generated_at: "2026-11-16T00:00:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/transformation-plan.md
  - reports/03_design/adr/adr-012-checkout-shared-cluster-one-phase-commit.md
  - reports/03_design/adr/adr-013-sync-commands-and-outbox-events-per-edge.md
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/state-machines/state-machine-manifest.json
  - reports/03_design/state-machines/state-machine-order.md
  - reports/03_design/state-machines/state-machine-payment.md
  - reports/03_design/scalardb-schema.md
  - reports/01_analysis/data-model-analysis.md
  - work/context.md
---

# ScalarDB Transaction Design — ec-monolith

## ELI5 — the short version

Think of checkout as signing a contract in two sittings (an analogy). In the first sitting the shop
writes down the order, holds the items and opens a payment slip, all at once or not at all. Then
the card company is asked, which can be slow and cannot be "undone" by the database. In the second
sitting the shop records the card company's answer, confirms or cancels the order and either uses
or returns the held items, again all at once. If the shop crashes between the sittings, a
background clerk asks the card company what happened and finishes the second sitting.

**What it means for you**
- No item is ever held without an order, and no order is confirmed without a recorded payment.
- A declined card leaves a cancelled order and a failed payment on record.
- A crash in the middle is repaired automatically, not by hand.
- Two buyers grabbing the last unit at the same moment cannot both get it. One of them retries and
  gets "out of stock".

**What you are asked to decide**
- OQ-026: ScalarDB Cluster licence and version. Without it, checkout switches to a compensation-based design.
- OQ-030 / OQ-023: how long a checkout may stay unfinished before the background clerk resolves it.
- OQ-037: which card company, and whether it supports repeat-safe charge requests and status lookups.
- OQ-002 / OQ-018 to OQ-020: confirm that checkout must be all-or-nothing.

## Mechanism selection

The cross-service mechanism was decided by design-microservices in **ADR-012** (`proposed`).
This document builds on it and does not re-record it. The options were evaluated in the order of
@rules/scalardb/scalardb-cross-service-transactions.md:

| # | Option | Verdict | Why |
|---|--------|---------|-----|
| 1 | **Shared cluster, one-phase commit (Microservice Transaction API, `transaction_coordinator.enabled=false`)** | **Chosen** | Every service can reach one ScalarDB Cluster (ADR-014). This is the documented recommendation "whenever possible": no Coordinator node and the fewest resources |
| 2 | Microservice Transaction API on separated clusters with a Transaction Coordinator | Not needed | Same application code. No resource-isolation or per-team-administration requirement. Moving to it later is a configuration change only |
| 3 | Application-driven 2PC interface | Rejected | Deprecated as of 3.19 and absent from Core 3.20.0. Nothing forces it: no Spring Data JDBC, no pre-3.19 pin |
| 4 | ScalarDB Saga (3.20 GA) | Fallback only | Applies if OQ-026 answers "Community, no Cluster" or OQ-002 accepts eventual consistency. ADR-012 is then superseded, and this document gains the saga participant-readiness table and checklist |

Edition, version and interface: ScalarDB Cluster 3.20, Enterprise Standard, Java CRUD API (ADR-014).
Backend: one MySQL 8 (ADR-015).

## Transaction catalog

The `T1`–`T8` of target-architecture.md become stable IDs here. "Global" means a Microservice
Transaction API global transaction in the shared cluster: order-service begins and commits, and the
other services run branches.

| TX | Alias | Name | Services and tables written | Kind | Consistency class | Aggregate commands |
|----|-------|------|-----------------------------|------|-------------------|--------------------|
| TX-001 | T1 / TX-A | Checkout reserve | ordering (orders, order_lines, customer_orders, order_status_history, outbox), inventory (stock_records, stock_reservations), payment (payments, payment_status_history, pending_checkouts) | Global, one commit | **distributed** | Order.placeOrder, StockRecord.reserveStock (per line), Payment.chargePayment |
| TX-003 | T2 | Provider charge | none (external call by payment-service through the ACL) | No transaction | external | — |
| TX-002 | T3 / TX-B | Checkout settle | ordering (orders, order_status_history, outbox), inventory (stock_records, stock_reservations), payment (payments, payment_status_history, pending_checkouts) | Global, one commit | **distributed** | approve path: Payment.approveCharge, Order.confirm, StockRecord.commitReservation. Decline path: Payment.declineCharge, Order.cancel, StockRecord.releaseReservation |
| TX-004 | T4 | Checkout reconciler | runs TX-002 through order-service after a provider status query | Lease-guarded job, then TX-002 | distributed (via TX-002) | as TX-002, actor `reconciler` |
| TX-005 | T5 | Cancel after confirmation (conditional, OQ-017) | ordering, inventory (stock return, a new command); then provider refund; then a local payment transaction | Global, then external, then local | distributed + local | Order.cancel from CONFIRMED (new), StockRecord stock return (new), Payment.refundPayment |
| TX-006 | T6 | Product registered → stock record | catalog (products, outbox), later inventory (stock_records, processed_events) | Two local transactions joined by an event | eventual | openStockRecord |
| TX-007 | T7 | Points award / notification | loyalty (points_accounts, points_entries, processed_events) | Local, event-fed | eventual | — (conditional, OQ-003) |
| TX-008 | T8 | Ship / deliver | ordering (orders, order_status_history) | Local | local | Order.ship, Order.deliver (OQ-006) |

TX numbers follow the T numbering of target-architecture.md, so TX-003 (the external call) sits
between TX-001 and TX-002 in time.

### Consistency classes versus the aggregate and state-machine documents

aggregate-manifest.json and state-machine-manifest.json mark every command and transition
`consistency: local`, which is **assumed**, resting on the unasked OQ-018 to OQ-020. Under ADR-012,
the following are **distributed**, because they commit in one global transaction with writes in
other aggregates and services:

| Command / transition | Documents saying `local` | Class under this design | TX |
|----------------------|--------------------------|-------------------------|----|
| Order.placeOrder | aggregate-order.md | distributed | TX-001 |
| Order.confirm (PENDING → CONFIRMED), Order.cancel (PENDING → CANCELLED) | aggregate-order.md, state-machine-order.md | distributed | TX-002 |
| StockRecord.reserveStock | aggregate-stock-record.md | distributed | TX-001 |
| StockRecord.commitReservation, releaseReservation | aggregate-stock-record.md | distributed | TX-002 |
| Payment.chargePayment | aggregate-payment.md | distributed | TX-001 |
| Payment.approveCharge, declineCharge | aggregate-payment.md, state-machine-payment.md | distributed | TX-002 |
| Order.ship, Order.deliver, StockRecord.setOnHandQuantity, openStockRecord | — | local (agrees) | TX-008, local |

These documents belong to design-aggregate and design-state-machine. They are not edited here.
The mismatch is listed under Open Items.

## TX-001 — Checkout reserve

```mermaid
sequenceDiagram
    participant O as order-service
    participant I as inventory-service
    participant P as payment-service
    participant DB as ScalarDB Cluster
    O->>O: GetProductsForCheckout (catalog, outside the tx)
    O->>DB: begin global tx, own branch
    O->>DB: insert orders, order_lines, customer_orders, order_status_history(seq 1), outbox OrderPlaced
    O->>I: ReserveStock(txId, orderId, lines)
    I->>DB: beginBranch(txId), per line: get stock_records, check available, update reserved, insert stock_reservations OPEN
    I-->>O: branch end SUCCESS, or FAILURE with insufficient-stock
    O->>P: ChargePayment branch(txId, orderId, amount, cardLastFour)
    P->>DB: beginBranch(txId), scan payments(orderId), insert attempt n PENDING, history, pending_checkouts
    P-->>O: branch end SUCCESS
    O->>DB: own branch end SUCCESS, commit
```

| Step | Rule |
|------|------|
| IDs | `order_id` is generated by order-service **before** `begin`, so a retry of TX-001 or an unknown commit outcome can be checked by key |
| Insufficient stock | inventory ends its branch with `FAILURE`, and order-service rolls back the global transaction. Nothing persists, and the buyer gets an out-of-stock error (design-api). No compensation is needed |
| Payment idempotency | chargePayment scans the `payments` partition. If an attempt is PENDING or SUCCESS, it returns that attempt. Otherwise it inserts `attempt_no = max + 1`. Two concurrent calls insert the same key, and one fails at commit (closes the write-skew window, see "Isolation level") |
| Branch rules | Every branch ends exactly once. `end(SUCCESS)` fails if a `Scanner` is still open. Commit only after every branch has ended `SUCCESS`. Rollback does not end branches |
| Retry | `CrudConflictException` / `CommitConflictException`: roll back, then re-run the **whole** TX-001 in every service (3 attempts, jittered backoff from 100 ms), with the same `order_id` |
| Unknown outcome | `UnknownTransactionStatusException` on commit: do **not** roll back and do **not** call the provider. Re-read `orders(order_id)` in a new transaction. If the order exists, continue with TX-003. If not, re-run TX-001 with the same `order_id`. If it is still unknown, answer the buyer "processing" (OQ-033, design-api). An order that does exist reaches TX-004 through `pending_checkouts` |

## TX-003 — Provider charge (outside any transaction)

payment-service calls the provider through its anti-corruption layer (ADR-009), with idempotency
key = `order_id` + `attempt_no`, and stores the provider's charge ID in `payments.provider_ref`
in TX-002. The card data path is design-api's (OQ-032). A timeout leaves the attempt PENDING, and
recovery is TX-004's.

## TX-002 — Checkout settle

| Path | Writes, in one global transaction |
|------|-----------------------------------|
| Approved | payments attempt PENDING → SUCCESS (+ history, + provider_ref); orders PENDING → CONFIRMED (+ history, + outbox `OrderConfirmed`); per line `stock_reservations` OPEN → COMMITTED, `on_hand -= q`, `reserved -= q`; delete `pending_checkouts` row |
| Declined | payments PENDING → FAILED (+ history, decline_reason); orders PENDING → CANCELLED, reason `payment-declined` (+ history); per line OPEN → RELEASED, `reserved -= q`; delete `pending_checkouts` row |

- **Guard re-check inside the transaction.** Each branch re-reads its rows and checks the guard:
  Order PENDING, Payment attempt PENDING, reservation OPEN. If the checkout was already settled by
  the competing path (normal flow vs. reconciler), the guard fails. The verdict follows OQ-028 /
  OQ-029: the recommended verdict is **ignore**, a no-op returning the current state. The current
  default is reject, in which case the losing path maps the 409 to "already settled" and stops.
- **Approved charge on a cancelled order.** If the guard finds the Order already CANCELLED (for
  example a reconciler timeout decided first) while the provider approved, TX-002's decline path
  cannot apply. payment-service records SUCCESS in a local payment transaction and issues a refund
  (`refundPayment`, SUCCESS → REFUNDED). This is the T4 refund case of ADR-012.
- Retry and unknown outcome are handled as in TX-001. An unknown TX-002 commit leaves the
  `pending_checkouts` row in place if it did not commit, so TX-004 picks the checkout up.
- Outbox `OrderConfirmed` is written only on the approved path. `OrderCancelled` stays internal
  (target-architecture.md, "Domain events — consumer side").

## TX-004 — Checkout reconciler

A job in payment-service. It holds the `checkout-reconciler` lease in `payment.job_leases`. It
walks `pending_checkouts` buckets older than `now − hold time − grace`, starting from its
persisted checkpoint. For each row it queries the provider by idempotency key, then calls
order-service's internal `SettleCheckout(orderId, outcome, actor=reconciler)`. That command runs
the same TX-002 code path, so there is one settle implementation. The outcome mapping is:

| Provider answer | Action |
|-----------------|--------|
| approved | TX-002 approved path |
| declined | TX-002 declined path |
| not found (the charge never reached the provider) | TX-002 declined path, with order reason `checkout-timeout` (OQ-030) |
| unreachable / unknown | Leave the row, retry on the next run, and alert after N runs (design-observability) |

Hold time: TBD (OQ-030). Reservation expiry (OQ-023) needs no separate sweeper. TX-001 creates the
order, the reservation and the PENDING payment atomically, so every OPEN reservation belongs to a
checkout listed in `pending_checkouts`. Resolving the checkout releases or commits the reservation.
If OQ-023 is answered "no expiry", the reconciler still settles payments, and only the
`checkout-timeout` branch changes.

## TX-005 — Cancel after confirmation (conditional, OQ-017)

Applies only if OQ-017 allows it. The sequence is:

1. A global transaction moves Order CONFIRMED → CANCELLED and returns stock, which needs a new
   StockRecord command.
2. The provider refund is called by idempotency key `order_id:refund`.
3. A local payment transaction moves SUCCESS → REFUNDED.

A refund that fails after step 1 is retried by a refund job keyed on the same idempotency key.
The new transition and command belong to design-aggregate and design-state-machine (ADR-012
Consequences).

## Isolation level

All transactions run at Consensus Commit **SNAPSHOT** (the default). SNAPSHOT permits write skew
and read skew (`consensus-commit.md`, "Isolation levels"), so this design follows one rule:

> **Every invariant a transaction checks is checked on a record that the same transaction also
> writes**, or on a primary key that it inserts.

That turns any interleaving into a write-write conflict that OCC detects:

| Invariant | Record checked | Record written | Closed by |
|-----------|----------------|----------------|-----------|
| available >= quantity (BR-04) | `stock_records[P]` | same row | write-write conflict |
| at most one PENDING-or-SUCCESS attempt per order (OQ-024) | `payments[order]` partition | insert `(order, max+1)` | primary-key collision |
| guard on Order / Payment / reservation status (TX-002) | the row | same row | write-write conflict |
| transition order of history rows | `orders.status_seq`, `payments.status_seq` | same row | write-write conflict |

A future transaction that checks a record it does not write (for example "no open order exists for
this customer") must run at `SERIALIZABLE`. It is set per transaction with the
`cc-transaction-isolation` attribute, not globally. generate-scalardb-code adds a test per
invariant above.

## SQL access paths

| Path | Decision | Reason |
|------|----------|--------|
| ScalarDB SQL / JDBC (`jdbc:scalardb:`) | Not used | Enterprise Premium only (ADR-014 chose Standard). No consumer needs SQL. The Microservice Transaction API is CRUD-only on 3.19 |
| PostgreSQL wire protocol (Cluster 3.20) | Not used | No psql, BI or non-Java client reads ScalarDB-managed data. A reporting consumer goes to ScalarDB Analytics (ADR-017, trigger 3) |
| ScalarDB Native JDBC | Not used in the target. **Recommended for the transformation's rollback window only** (scalardb-migration.md, Phase M2) | The legacy monolith stops writing native SQL once step 2 lands. During the step 2 bake period, a JPA rollback path must not write ScalarDB-managed tables directly. Native JDBC is the only safe way for it to do so (not bundle-pinned: `scalar-labs/scalardb-native-jdbc` 3.20.0) |

**What no path enforces.** No database constraint guards ScalarDB-managed tables: no CHECK, no
foreign key, no unique index beyond the primary key, and no row lock visible to other
applications. The invariants listed in scalardb-schema.md, "Invariants the database does not
enforce", hold only for writers that go through the aggregates. **Every application on these
tables uses SNAPSHOT.** That includes the Native JDBC rollback path, which must use
`TRANSACTION_REPEATABLE_READ` with `scalar.db.jdbc.isolation_level=REPEATABLE_READ`. Any tool
writing the MySQL tables directly (an ad hoc `UPDATE`, a migration script) bypasses Consensus
Commit and is forbidden. Imports go through Schema Loader import or ScalarDB Data Loader
(scalardb-migration.md).

## Checkout process durability (saga checklist, applied to a non-saga process)

The checkout is **not** a ScalarDB Saga: TX-001 and TX-002 are ACID global transactions. The
mandatory saga checklist therefore does not apply as such. The process still has an external,
non-transactional step between two transactions, so each point is answered here so that a
reviewer does not read silence as "undecided".

### Participant readiness

Horizon: from TX-001's commit to a terminal Order state = hold time + grace + reconciler period.
TBD (OQ-030).

| Step | Participant | Idempotency mechanism | Duplicate response | Compensation (deadline) | Outcome query | TCC decomposition | Rate limit / latency | Evidence | Disposition |
|------|-------------|-----------------------|--------------------|-------------------------|---------------|-------------------|----------------------|----------|-------------|
| reserve, settle | own: inventory-service | natural_key (`product_id`, `order_id`) | same_result (guard) | not needed (inside a global tx) | get | not_possible (ACID branch) | — | scalardb-schema.md, design-api contract | — |
| charge record, settle | own: payment-service | natural_key (`order_id`, `attempt_no`) | same_result | not needed (inside a global tx) | get | not_possible | — | scalardb-schema.md | — |
| charge (TX-003) | external: payment provider, TBD (OQ-037) | unknown (assumed: key `order_id:attempt_no`) | unknown | refund, deadline unknown | unknown (assumed: status by key) | unknown (authorize/capture would allow reserve/confirm) | unknown | OQ-037 (integration owner) | **pivot_or_exclude** (the reconciler also queries the outcome before any retry, see TX-004) |

### Six points

| # | Point | Answer |
|---|-------|--------|
| 0 | Participant readiness | Table above. The provider row is `unknown` and recorded as OQ-037 |
| 1 | Durable start | The checkout's state (Order PENDING, Payment PENDING, `pending_checkouts` row) is committed **in TX-001**, before the provider is called. There is no in-memory handoff |
| 2 | Enumeration | `payment.pending_checkouts`, bucketed by 5 minutes, lists unsettled checkouts without a cross-partition scan |
| 3 | Recovery ownership | TX-004 under a lease (`job_leases`: owner_id / lease_until compare-and-set takeover). A dead order-service cannot strand a checkout |
| 4 | Pivot | **TX-003, the provider charge.** Before it, everything rolls back atomically (TX-001 has no compensation). After it, everything rolls forward: TX-002 settles to CONFIRMED or CANCELLED, and an approved charge that cannot be settled is refunded |
| 5 | Idempotency guard semantics | The guards suppress re-execution only of an **applied** transition (PENDING → terminal). A FAILED charge attempt does not block a retry: a new attempt gets `attempt_no + 1`. A TX-001 or TX-002 that failed to commit leaves no state, so it is retryable |

## TCC / expiring-state checklist

This applies to the reconciler (TX-004), the only time-driven mechanism. It also covers
reservation expiry (see TX-004).

| # | Point | Design |
|---|-------|--------|
| 1 | Sweeper exclusivity | The instance takes `payment.job_leases['checkout-reconciler']` by compare-and-set: it reads the row and updates `owner_id` and `lease_until = now + 60 s` only if `lease_until < now − grace` or the owner is itself. A conflicting update loses under OCC. The lease is renewed each batch, and the work stops if renewal fails |
| 2 | Catch-up | The checkpoint is persisted in the same row, in the transaction that advances it. It holds the **oldest bucket that may still hold rows**, and it advances only past buckets that are empty. A row left behind (provider unreachable) therefore keeps its bucket in every later run, and nothing is stranded. After an outage the job resumes from the checkpoint and walks every bucket up to `now − hold time − grace`. It never starts from "now" |
| 3 | Clock skew | All instances are NTP-synchronized, with a maximum skew assumed below 5 s. The grace window is 30 s, added to the hold time (TBD (OQ-030)) and to the lease expiry. `created_at` is written by the payment-service instance that runs the TX-001 branch |
| 4 | In-transaction expiry race | The reconciler never writes directly. It calls `SettleCheckout`, whose TX-002 re-checks the guards in-transaction (Order PENDING, attempt PENDING, reservation OPEN). If the normal TX-002 commits first, the reconciler's attempt conflicts or finds terminal states and becomes a no-op (OQ-028 / OQ-029). If the reconciler commits first, the late normal TX-002 does the same. A late provider approval after a `checkout-timeout` cancel triggers the refund rule of TX-002. The provider status query before any decline keeps this rare |

## Exception handling summary

| Exception | Where | Handling |
|-----------|-------|----------|
| `CrudConflictException`, `CommitConflictException` | any CRUD call or commit | Roll back, end branches with FAILURE, retry the whole global transaction |
| `UnsatisfiedConditionException` | conditional updates | Business rejection (guard), no retry |
| `UnknownTransactionStatusException` | commit of TX-001 / TX-002 | No rollback. Resolve by re-reading by key. Unresolved checkouts reach TX-004 |
| `TransactionNotFoundException` | `beginBranch` | The orchestrator rolled back or timed out. The branch reports FAILURE |
| `IllegalStateException` on `end(SUCCESS)` | branch code | Programming error (double end or an open scanner). Fail the request, and tests cover it |

Mapping to RFC 9457 problem types is design-api's (@rules/api/api-error-standard.md).

## Configuration (every service, shared cluster)

```properties
scalar.db.transaction_manager=cluster
scalar.db.contact_points=indirect:scalardb-cluster-node
scalar.db.cluster.client.transaction_coordinator.enabled=false
# Consensus Commit isolation (default stated explicitly; set on the cluster nodes)
scalar.db.consensus_commit.isolation_level=SNAPSHOT
```

Keys come from @rules/scalardb/scalardb-cross-service-transactions.md (verified against the 3.20 Cluster configuration
reference) and `consensus-commit.md`. Cross-partition scan is enabled per operation for catalog
only (scalardb-schema.md, catalog tables).

## Open items

| Item | Owner | Action |
|------|-------|--------|
| Commands and transitions in TX-001 / TX-002 are `local` in aggregate-manifest.json and state-machine-manifest.json, but `distributed` here | design-aggregate, design-state-machine | Re-run once OQ-002 / OQ-018 to OQ-020 are answered (review-consistency finding) |
| Cancel after confirmation (TX-005) needs CONFIRMED → CANCELLED and a stock-return command | design-aggregate, design-state-machine | Add if OQ-017 allows |
| Reconciler timeout transitions (`checkout-timeout`) are not in STM-001 / STM-002 | design-state-machine | Add once OQ-030 is answered |
| Provider capabilities unknown | integration owner | OQ-037 |
| Buyer response when TX-001 / TX-002 outcome is unknown | design-api | OQ-033 |
| Cross-reference lint: phantom section references at state-machine-payment.md lines 56 and 191 and state-machine-order.md line 210 | design-state-machine | Qualify the references with the target file name |
| Cross-reference lint (ns-variant): target-architecture.md line 67 uses the plural table word next to the singular `payment` schema name | design-microservices | Correct the wording |

## Open questions

| ID | Question | Status | Affects here |
|----|----------|--------|--------------|
| OQ-002 | Atomic or compensated checkout | unasked | Mechanism (ADR-012) |
| OQ-018 / OQ-019 / OQ-020 | Consistency class per aggregate command | unasked | Consistency table |
| OQ-026 | ScalarDB edition and version | unasked | Option 1 vs. Saga fallback |
| OQ-017 | Cancel after confirmation | unasked | TX-005 |
| OQ-023 | Reservation expiry | unasked | TX-004 |
| OQ-028 / OQ-029 | Repeat transitions ignored or rejected | unasked | TX-002 guard verdict |
| OQ-030 | Hold time for unsettled checkouts | unasked | TX-004, horizon |
| OQ-033 | Buyer response on unknown outcome | unasked | TX-001 |
| OQ-037 | Payment provider capabilities | unasked | TX-003, readiness table |
