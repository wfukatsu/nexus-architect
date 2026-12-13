---
title: "ScalarDB Schema Design — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-scalardb
generated_at: "2026-11-16T00:00:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/transformation-plan.md
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/state-machines/state-machine-manifest.json
  - reports/03_design/adr/adr-012-checkout-shared-cluster-one-phase-commit.md
  - reports/03_design/adr/adr-013-sync-commands-and-outbox-events-per-edge.md
  - reports/01_analysis/data-model-analysis.md
  - reports/01_analysis/er-diagram-current.md
  - reports/before/ec-monolith/technology-stack.md
  - work/context.md
---

# ScalarDB Schema Design — ec-monolith

## ELI5 — the short version

Think of the new data layer as a set of labelled drawers, one cabinet per service (an analogy).
Each order, each product's stock and each order's payments sit together in their own drawer, so a
change touches one drawer and never has to search the whole cabinet. Where people need to look
things up a different way, such as "all my orders, newest first", we keep a small extra index card
that is written at the same moment as the order.

**What it means for you**
- An order, its lines and its payment attempts are always found in a single lookup.
- Declined payments and every status change are kept as a history, not lost.
- A very popular product is the one place where two buyers can collide. Ordinary traffic is fine,
  but flash sales would need an extra step.
- Everything runs on one MySQL database, like today, so there is only one database to run.

**What you are asked to decide**
- OQ-026: which ScalarDB licence and version to buy (the design assumes Cluster 3.20).
- OQ-035: confirm one MySQL for everything, instead of the three-database sketch in the README.
- OQ-036: expected peak traffic and response-time targets. Several "no extra copy" decisions rest on them.
- OQ-038: approve ADR-014 to ADR-018.

## Scope, version and grounding

| Item | Value |
|------|-------|
| Product / version | ScalarDB **3.20** (newest `supported` line, OKF bundle v1.3.0, `products/scalardb/3.20/`, patch 3.20.0). Not pinned by the project: TBD (OQ-026). Working assumption in ADR-014 |
| Edition | ScalarDB Cluster, **Enterprise Standard**, assumed (ADR-014, `proposed`). It is needed because ADR-012 uses the Microservice Transaction API |
| Interface | Java CRUD API only. No SQL, JDBC, GraphQL or PostgreSQL wire protocol (see scalardb-transaction.md, "SQL access paths") |
| Storage backend | One MySQL 8 database through the JDBC adapter for every namespace (ADR-015, `proposed`, OQ-035) |
| Isolation | Consensus Commit `SNAPSHOT` (default). The rule that makes it sufficient is in scalardb-transaction.md, "Isolation level" |
| Learned rules | None apply (`learned_rules.py list scope=design-scalardb` returned no rules) |
| Grounding | `data-modeling.md`, `design.md`, `consensus-commit.md`, `database-adapters.md`, `api-guide.md` (cross-partition scan attributes), `scalardb-cluster/deployment-patterns-for-microservices.md`. Resource URLs: https://scalardb.scalar-labs.com/docs/latest/data-modeling/, https://scalardb.scalar-labs.com/docs/latest/consensus-commit/, https://scalardb.scalar-labs.com/docs/latest/database-adapters/ |

### Version decision

| Dependency | Chosen | Latest stable | Released | Source | Why this one | Rejected |
|------------|--------|---------------|----------|--------|--------------|----------|
| ScalarDB Cluster (server) and `scalardb-cluster-java-client-sdk` | 3.20.0 (assumed) | 3.20.0 | per bundle v1.3.0 (2026-10-31) | OKF `products/scalardb/index.md` | Newest supported line. The Microservice Transaction API is documented in the 3.20 guide pages | 3.19 (acceptable, older guide pages), 3.18 and below (no Microservice Transaction API) |

The version is **not** mirrored to `work/version-decisions.json`. It needs a licensed edition, which
@rules/delivery/dependency-versions.md §4 says must always be confirmed, and OQ-026 is unasked.
generate-scalardb-code writes the entry once OQ-026 is answered.

## Key strategy (ADR-016)

1. **Partition key = the aggregate root's identity.** Interior entities are clustering rows in the
   same partition, so one aggregate is one partition and one OCC scope (AGG-001, AGG-002, AGG-003).
2. **Every other lookup is an index table written in the same transaction**, not a secondary index.
   Secondary-index reads span all partitions (`data-modeling.md`, "Try to avoid using secondary
   indexes").
3. **Identifiers are application-generated UUID strings** (`TEXT`). ScalarDB has no auto-increment.
   The legacy BIGINT IDs survive only as a migration mapping (scalardb-migration.md).
4. **Money is `BIGINT` in minor units.** ScalarDB has no DECIMAL type (`database-adapters.md` type
   table). The legacy `DECIMAL(38,2)` columns therefore change type. The currency column exists only
   if OQ-007 does not answer "JPY only": `currency` TEXT, TBD (OQ-007).
5. **No DB-specific features on ScalarDB-managed tables.** There are no CHECK constraints, foreign
   keys, triggers or native ENUMs. Invariants live in the aggregates. Status values are `TEXT`,
   validated by the aggregate.
6. Cross-context references are ID-only (`customer_id`, `product_id`, `order_id`), the recommended
   answer to OQ-012. No cross-namespace foreign keys.

## Namespace summary

| Namespace | Owner | Tables | Participates in global transactions |
|-----------|-------|--------|-------------------------------------|
| `ordering` | order-service | 6 | Yes: coordinator of TX-001, TX-002, TX-005 |
| `inventory` | inventory-service | 3 | Yes: branch in TX-001, TX-002, TX-005 |
| `payment` | payment-service | 4 | Yes: branch in TX-001, TX-002 |
| `catalog` | catalog-service | 3 | No (local transactions only) |
| `customer` | customer-service | 1 | No |
| `loyalty` | loyalty-service (conditional, OQ-003) | 3 | No |
| `coordinator` | ScalarDB (created by Schema Loader `--coordinator`) | 1 | Consensus Commit state for all |

All tables are `"transaction": true`. No table mixes transactional and non-transactional access.
Every namespace sits on the one MySQL server (ADR-015). Consensus Commit adds its metadata columns
(`tx_id`, `tx_state`, `tx_version`, `tx_prepared_at`, `tx_committed_at` and a `before_` copy of
each column) to every table, which roughly doubles row width.

```mermaid
erDiagram
    ORDERS ||--|{ ORDER_LINES : "same partition order_id"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "same partition order_id"
    CUSTOMER_ORDERS }o--|| ORDERS : "index by customer_id"
    STOCK_RECORDS ||--o{ STOCK_RESERVATIONS : "same partition product_id"
    PAYMENTS ||--o{ PAYMENT_STATUS_HISTORY : "same partition order_id"
    PENDING_CHECKOUTS }o--|| PAYMENTS : "index by time bucket"
    ORDERS ||..o{ PAYMENTS : "ID-only order_id"
    ORDERS ||..o{ STOCK_RESERVATIONS : "ID-only order_id"
```

### Ordering tables (namespace `ordering`)

#### orders

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| order_id | TEXT | Partition | UUID, generated by order-service at placeOrder |
| customer_id | TEXT | | Identity-provider subject (ADR-003). ID-only |
| status | TEXT | | PENDING / CONFIRMED / CANCELLED / SHIPPED / DELIVERED (SHIPPED and DELIVERED TBD (OQ-006)). State column of STM-001 |
| total_amount | BIGINT | | Minor units. Computed by the root (INV-1), never accepted from the caller |
| currency | TEXT | | Only if not JPY-only: TBD (OQ-007) |
| cancel_reason | TEXT | | `insufficient-stock`, `payment-declined`, `checkout-timeout` (OQ-030) |
| status_seq | INT | | Last `order_status_history.seq` written. Every transition increments it, so concurrent transitions conflict on this row |
| placed_at | TIMESTAMPTZ | | |
| updated_at | TIMESTAMPTZ | | |

Access: `Get(order_id)` (byId), plus the lines in the same partition. Written by TX-001 (create),
TX-002 (confirm or cancel), TX-005 (cancel after confirmation, OQ-017) and TX-008 (ship, deliver).

#### order_lines

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| order_id | TEXT | Partition | Same partition as `orders` |
| line_no | INT | Clustering ASC | Local identity of OrderLine |
| product_id | TEXT | | ID-only reference to catalog |
| product_name | TEXT | | Snapshot at placeOrder (BR-06, INV-3) |
| unit_price | BIGINT | | Snapshot, minor units (BR-06) |
| quantity | INT | | > 0 (INV-2, checked by the root) |

Written once in TX-001 and never updated (INV-3).

#### customer_orders

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| customer_id | TEXT | Partition | |
| placed_at | TIMESTAMPTZ | Clustering DESC | Newest first |
| order_id | TEXT | Clustering ASC | Tie-breaker |
| total_amount | BIGINT | | Immutable copy, so a history page needs no Get per row for the total |

Index table for `GetMyOrders` (repository lookup byCustomerId, specification IsOwnedBy). Written
once in TX-001 and holds only immutable columns, so order transitions never touch it. The current
status is read from `orders` per row on the page (page size is bounded by design-api).

#### order_status_history

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| order_id | TEXT | Partition | |
| seq | INT | Clustering ASC | 1 = creation (PENDING) |
| from_status | TEXT | | Empty for creation |
| to_status | TEXT | | |
| event | TEXT | | placeOrder / confirm / cancel / ship / deliver |
| actor | TEXT | | Checkout process, reconciler, administrator ID |
| reason | TEXT | | |
| correlation_id | TEXT | | Global transaction ID or request ID |
| occurred_at | TIMESTAMPTZ | | |

STM-001 `history.store`. Appended in the same transaction as each transition (ADR-018).

#### outbox

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| shard | INT | Partition | `hash(order_id) mod 8`, which spreads relay work and inserts |
| created_at | TIMESTAMPTZ | Clustering ASC | |
| event_id | TEXT | Clustering ASC | UUID. Consumers de-duplicate on it |
| event_type | TEXT | | `OrderPlaced`, `OrderConfirmed` (ADR-013) |
| aggregate_id | TEXT | | order_id |
| payload | TEXT | | JSON: IDs and values only |
| published_at | TIMESTAMPTZ | | Null until relayed. Rows are retained (retention period set by design-observability / operations) |

Written inside TX-001 (`OrderPlaced`) and TX-002 (`OrderConfirmed`). The relay scans each shard
forward from the checkpoint it keeps in `job_leases`, using a clustering-key range, not a filter.
Delivery is at-least-once.

#### job_leases

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| job_name | TEXT | Partition | `outbox-relay-<shard>` |
| owner_id | TEXT | | Instance holding the lease |
| lease_until | TIMESTAMPTZ | | Compare-and-set takeover after expiry plus grace |
| checkpoint | TEXT | | Last relayed `(created_at, event_id)` |

The lease and checkpoint pattern is described in scalardb-transaction.md, "TCC / expiring-state checklist".

A table for placeOrder replay keyed by idempotency key is **not** included. It is conditional on
OQ-028 (recommended: replay by key). If the answer is replay, design-api's `Idempotency-Key` maps to
a seventh table, `place_order_requests` (partition `customer_id`, clustering `idempotency_key`,
column `order_id`), written in TX-001, and the summary count above changes.

### Inventory tables (namespace `inventory`)

#### stock_records

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| product_id | TEXT | Partition | One StockRecord per product (ADR-008). The repository lookups byId and byProductId are the same key |
| on_hand | INT | | >= 0 (INV-1, BR-17) |
| reserved | INT | | Sum of OPEN reservations, 0 <= reserved <= on_hand (INV-2) |
| updated_at | TIMESTAMPTZ | | |

#### stock_reservations

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| product_id | TEXT | Partition | Same partition as `stock_records` |
| order_id | TEXT | Clustering ASC | Reservation identity = order ID, the recommended answer to OQ-023 |
| quantity | INT | | > 0 (INV-3) |
| status | TEXT | | OPEN / COMMITTED / RELEASED |
| reserved_at | TIMESTAMPTZ | | |
| closed_at | TIMESTAMPTZ | | |

reserveStock inserts an OPEN row and raises `stock_records.reserved` in the same transaction.
commitReservation and releaseReservation close the row and adjust `on_hand` / `reserved`.
Closed rows are kept for traceability and can be archived by a retention job (TBD with operations).

#### processed_events

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| event_id | TEXT | Partition | |
| consumer | TEXT | Clustering ASC | `open-stock-record` |
| processed_at | TIMESTAMPTZ | | |

Idempotent consumption of `ProductRegistered` (R-05, orphan until OQ-021). The insert is in the
same transaction as openStockRecord.

### Payment tables (namespace `payment`)

#### payments

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| order_id | TEXT | Partition | Idempotency key of ChargePayment (ADR-009, ADR-012) |
| attempt_no | INT | Clustering ASC | 1, 2, ... A new attempt only when no attempt is PENDING or SUCCESS. The deterministic next number makes concurrent charges collide on the primary key (OQ-024 recommended) |
| payment_id | TEXT | | `<order_id>:<attempt_no>`, exposed by design-api |
| amount | BIGINT | | Minor units, > 0 |
| currency | TEXT | | Only if not JPY-only: TBD (OQ-007) |
| status | TEXT | | PENDING / SUCCESS / FAILED / REFUNDED. State column of STM-002 |
| card_last_four | TEXT | | Exactly 4 digits (INV-2, BR-10). Never the full number |
| provider_ref | TEXT | | The provider's charge ID, used by the reconciler's status query |
| decline_reason | TEXT | | |
| status_seq | INT | | Last history sequence for this attempt |
| created_at | TIMESTAMPTZ | | |
| updated_at | TIMESTAMPTZ | | |

#### payment_status_history

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| order_id | TEXT | Partition | Same partition as `payments` |
| attempt_no | INT | Clustering ASC | |
| seq | INT | Clustering ASC | |
| from_status | TEXT | | |
| to_status | TEXT | | |
| event | TEXT | | chargePayment / approveCharge / declineCharge / refundPayment |
| actor | TEXT | | Checkout process, provider ACL, reconciler |
| reason | TEXT | | |
| correlation_id | TEXT | | |
| occurred_at | TIMESTAMPTZ | | |

STM-002 `history.store` (ADR-018).

#### pending_checkouts

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| bucket | BIGINT | Partition | `floor(epoch_minutes(created_at) / 5)` |
| created_at | TIMESTAMPTZ | Clustering ASC | |
| order_id | TEXT | Clustering ASC | |
| attempt_no | INT | | |

Enumeration index for the reconciler (TX-004). The payment branch inserts a row in TX-001 and
deletes it in TX-002. The reconciler walks buckets forward from its checkpoint without a
cross-partition scan. Each checkout is a distinct record, so concurrent inserts and deletes never
conflict with one another.

#### job_leases

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| job_name | TEXT | Partition | `checkout-reconciler` |
| owner_id | TEXT | | |
| lease_until | TIMESTAMPTZ | | |
| checkpoint | TEXT | | Oldest `bucket` that may still hold rows. It advances only past buckets that are empty (see scalardb-transaction.md, TX-004) |

### Catalog tables (namespace `catalog`)

#### products

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| product_id | TEXT | Partition | |
| name | TEXT | | |
| description | TEXT | | Up to 2000 characters, validated by the application |
| price | BIGINT | | Minor units, >= 0 (validated) |
| currency | TEXT | | Only if not JPY-only: TBD (OQ-007) |
| category | TEXT | | Free text as today. A category entity is a catalog decision (OQ-021) |
| active | BOOLEAN | | Listing and checkout show only active products (BR-03) |
| created_at | TIMESTAMPTZ | | |
| updated_at | TIMESTAMPTZ | | |

`GetProduct` and `GetProductsForCheckout` are `Get` calls by key. `ListProducts` and
`SearchProducts` are **cross-partition scans with filtering and ordering**. They are enabled per
operation with the `CROSS_PARTITION_SCAN_*` attributes (3.20 `api-guide.md`, "Enable
cross-partition scan per operation") rather than globally, using conditions `active = true`,
`category = ?` and `name LIKE ?` (`isLikeText`, parameterized, which also closes SEC-01). Ordering
by name is supported on JDBC backends. **Cost:** every such scan reads the whole table. That is
acceptable at the seed volume (10 products). Read-model trigger 2 in ADR-017 replaces it when the
product count or search latency exceeds OQ-036's target. If the pinned version lacks the
per-operation attribute (check the pinned `api-guide.md` when OQ-026 is answered), the three
`scalar.db.cross_partition_scan.*` keys are enabled in the cluster configuration instead.

#### outbox

Same shape as the ordering outbox table (`shard`, `created_at`, `event_id`, `event_type`,
`aggregate_id`, `payload`, `published_at`). It carries `ProductRegistered`, `ProductDeactivated` and
`PriceChanged`, which stay orphan events until OQ-021.

#### job_leases

Same shape as the ordering `job_leases`. Used by the catalog outbox relay.

### Customer tables (namespace `customer`)

#### customers

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| customer_id | TEXT | Partition | Equal to the identity provider's subject, so no lookup table is needed (ADR-002, ADR-003) |
| name | TEXT | | |
| contact_email | TEXT | | Uniqueness of the login e-mail (BR-01) is the identity provider's, not this table's |
| created_at | TIMESTAMPTZ | | |

Naming TBD (OQ-004).

### Loyalty tables (namespace `loyalty`, conditional on OQ-003)

#### points_accounts

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| customer_id | TEXT | Partition | |
| balance | BIGINT | | |
| updated_at | TIMESTAMPTZ | | |

#### points_entries

| Column | Type | Key | Notes |
|--------|------|-----|-------|
| customer_id | TEXT | Partition | |
| occurred_at | TIMESTAMPTZ | Clustering DESC | |
| order_id | TEXT | Clustering ASC | One award per order (BR-12) |
| points | BIGINT | | `floor(total / 100)`, unit TBD (OQ-007) |

#### processed_events

Same shape as the inventory `processed_events`, with consumer `award-points`.

### Coordinator tables (namespace `coordinator`)

#### state

Created by Schema Loader with `--coordinator`. It holds the Consensus Commit transaction states for
every namespace above. A schema that creates transactional tables without it is incomplete
(@rules/scalardb/scalardb-schema-design.md, "Coordinator Tables").

## Schema Loader file (excerpt: the checkout namespaces)

The full file, covering all namespaces, is generated by generate-scalardb-code from the tables
above. Format: `skills/common/references/schema-format.md`.

```json
{
  "ordering.orders": {
    "transaction": true,
    "partition-key": ["order_id"],
    "columns": {
      "order_id": "TEXT", "customer_id": "TEXT", "status": "TEXT", "total_amount": "BIGINT",
      "cancel_reason": "TEXT", "status_seq": "INT", "placed_at": "TIMESTAMPTZ", "updated_at": "TIMESTAMPTZ"
    }
  },
  "ordering.order_lines": {
    "transaction": true,
    "partition-key": ["order_id"],
    "clustering-key": ["line_no ASC"],
    "columns": {
      "order_id": "TEXT", "line_no": "INT", "product_id": "TEXT", "product_name": "TEXT",
      "unit_price": "BIGINT", "quantity": "INT"
    }
  },
  "ordering.customer_orders": {
    "transaction": true,
    "partition-key": ["customer_id"],
    "clustering-key": ["placed_at DESC", "order_id ASC"],
    "columns": { "customer_id": "TEXT", "placed_at": "TIMESTAMPTZ", "order_id": "TEXT", "total_amount": "BIGINT" }
  },
  "inventory.stock_records": {
    "transaction": true,
    "partition-key": ["product_id"],
    "columns": { "product_id": "TEXT", "on_hand": "INT", "reserved": "INT", "updated_at": "TIMESTAMPTZ" }
  },
  "inventory.stock_reservations": {
    "transaction": true,
    "partition-key": ["product_id"],
    "clustering-key": ["order_id ASC"],
    "columns": {
      "product_id": "TEXT", "order_id": "TEXT", "quantity": "INT", "status": "TEXT",
      "reserved_at": "TIMESTAMPTZ", "closed_at": "TIMESTAMPTZ"
    }
  },
  "payment.payments": {
    "transaction": true,
    "partition-key": ["order_id"],
    "clustering-key": ["attempt_no ASC"],
    "columns": {
      "order_id": "TEXT", "attempt_no": "INT", "payment_id": "TEXT", "amount": "BIGINT",
      "status": "TEXT", "card_last_four": "TEXT", "provider_ref": "TEXT", "decline_reason": "TEXT",
      "status_seq": "INT", "created_at": "TIMESTAMPTZ", "updated_at": "TIMESTAMPTZ"
    }
  },
  "payment.pending_checkouts": {
    "transaction": true,
    "partition-key": ["bucket"],
    "clustering-key": ["created_at ASC", "order_id ASC"],
    "columns": { "bucket": "BIGINT", "created_at": "TIMESTAMPTZ", "order_id": "TEXT", "attempt_no": "INT" }
  }
}
```

Load with `--coordinator` so the coordinator tables are created. The `currency` columns are added
only if OQ-007 requires them.

## Access patterns

| # | Query / command | Table(s) | Operation | Partitions touched |
|---|-----------------|----------|-----------|--------------------|
| A1 | placeOrder (TX-001, order branch) | orders, order_lines, customer_orders, order_status_history, outbox | Insert | 1 order, 1 customer, 1 outbox shard |
| A2 | reserveStock per line (TX-001) | stock_records, stock_reservations | Get + Update, Insert | 1 per product |
| A3 | chargePayment (TX-001) | payments, payment_status_history, pending_checkouts | Scan partition + Insert | 1 order, 1 bucket |
| A4 | settle (TX-002) | all of A1–A3 except customer_orders | Get + Update, Delete (pending row) | as A1–A3 |
| A5 | GetMyOrders | customer_orders, then orders | Scan partition (paged), Get per row | 1 + page size |
| A6 | GetOrder | orders, order_lines | Get + Scan partition | 1 |
| A7 | GetPaymentForOrder | payments | Scan partition | 1 |
| A8 | GetAvailability | stock_records | Get | 1 |
| A9 | ListProducts / SearchProducts | products | Cross-partition scan, filtered | all (see catalog cost note) |
| A10 | Reconciler enumeration | pending_checkouts | Scan per bucket | 1 per bucket |
| A11 | Outbox relay | outbox, job_leases | Scan range per shard | 1 per shard |

## OCC contention analysis

Target: conflict rate below 5% per transaction type. The estimate for two transactions writing the
same record is p ≈ λ × T, where λ is the rate of transactions touching that record and T is the
transaction's duration from first read to commit. TX-001 spans three services, so T is assumed at
about 100 ms (an assumption to be measured; no latency NFR exists, OQ-036).

| Record | Writers | Rate driver | Conflict estimate | Verdict |
|--------|---------|-------------|-------------------|---------|
| `stock_records` row of product P | TX-001 (reserve), TX-002 (commit or release), TX-005, setOnHandQuantity | checkouts per second on P (λ_P) | p ≈ 2 × λ_P × 0.1 s, since each checkout writes the row twice | **< 5% while λ_P < 0.25/s** (about 900 checkouts per hour on one product). **Hot spot** |
| `orders` row | TX-001 (insert), TX-002, reconciler TX-004, admin TX-008 | one order: normal path vs. reconciler | Only when the reconciler races a slow TX-002. The hold time (OQ-030) is chosen to make this rare | < 1% |
| `payments` partition | TX-001, TX-002, TX-004 | same as orders | same | < 1% |
| `customer_orders` partition | TX-001 only (distinct records) | one customer placing orders in parallel | Distinct clustering keys, so no write-write conflict | ~0% |
| `pending_checkouts` bucket | TX-001 insert, TX-002 delete (distinct records) | all checkouts in a 5-minute window | Distinct records, so no conflict | ~0% |
| `outbox` shard | TX-001, TX-002 inserts (distinct records), relay updates `published_at` | relay vs. nothing else (rows are immutable apart from `published_at`) | — | ~0% |
| `products` row | admin updates vs. readers | admin edits | Readers outside checkout (R-01 is outside the transaction) | ~0% |

**StockRecord mitigation, in order:**
1. Keep TX-001 short. The catalog query and the provider charge are outside it (ADR-012), and
   reservations for an order's lines are issued in a single branch call per order.
2. Retry the whole global transaction on `CommitConflictException` / `CrudConflictException`, with
   jittered backoff (3 attempts, starting at 100 ms, the upstream example).
3. Measure per-table conflict rate (design-observability). If OQ-036 states more than 0.25
   checkouts per second on one product, adopt **bucketed stock**: N `stock_records` rows per product
   (`product_id`, `bucket_no`), with reserve picking a random bucket that has enough availability
   and availability summed over buckets. This is a change to AGG-002 and needs design-aggregate to
   run again. It is held as the escalation step in ADR-016 and not adopted now.

**Readers on the hot row.** `GetAvailability` reads the same `stock_records` row. A read that meets
a record still being committed by a checkout can fail and retry, and it never blocks the writer.
This is read-model trigger 1 in ADR-017.

## Read model, CQRS and event sourcing decisions

Decided in ADR-017 (CQRS) and ADR-018 (event sourcing). Inputs: aggregate-manifest.json,
state-machine-manifest.json (history recorded for STM-001 and STM-002), the contention analysis
above. No `reports/04_quality/nfr.md` or requirements NFR table exists on this legacy path, so each
row is **assumed** and is revisited when OQ-036 is answered.

| Aggregate | Read model | CQRS | Event sourcing | Reason | Cost stated |
|-----------|-----------|------|----------------|--------|-------------|
| AGG-001 Order | none. `customer_orders` is an index table written in the same transaction, not a projection | no | no. Status history in `order_status_history`, same transaction (STM-001 history) | default. History is a single-partition read, and the lifecycle is short (≤ 5 states) | Projection lag 0. Rebuild n/a. Storage: 1 index row and about 3 history rows per order. **assumed** (OQ-036) |
| AGG-002 StockRecord | none | no | no | default. Availability is a single `Get`. Hot-row read contention is trigger 1 (ADR-017) | Lag 0. Readers may retry on a hot product. **assumed** (OQ-036) |
| AGG-003 Payment | none | no | no. `payment_status_history`, same transaction (STM-002 history) | default. No reporting consumer named. Analytics would be ScalarDB Analytics (Enterprise Option), trigger 3 | Lag 0. About 2 history rows per attempt. **assumed** (OQ-036) |
| Product (catalog, not an aggregate, OQ-021) | none (filtered cross-partition scan) | no | no | default at 10 products. Search index is trigger 2 | Full-table scan per search. **assumed** (OQ-036) |

## Invariants the database does not enforce

There are no CHECK constraints or foreign keys on ScalarDB-managed tables (key strategy item 5).
These rules are therefore enforced **only** by the aggregates, inside the transactions of
scalardb-transaction.md:

| Rule | Enforced by |
|------|-------------|
| on_hand >= 0 (BR-17), 0 <= reserved <= on_hand (BR-04, BR-05) | StockRecord root. Write-write conflict on the row serializes concurrent changes |
| total_amount = Σ unit_price × quantity (BR-07) | Order root at placeOrder |
| quantity > 0 (BR-19) | Order and StockRecord roots |
| at most one PENDING-or-SUCCESS payment per order (OQ-024) | Payment repository's check plus the deterministic `attempt_no` key |
| card_last_four is exactly 4 digits (BR-10) | Payment root |
| a referenced product, order or customer exists | Application rules only (OQ-012) |

## Open questions

| ID | Question | Status | Affects here |
|----|----------|--------|--------------|
| OQ-026 | ScalarDB edition and version | unasked | ADR-014, version decision |
| OQ-035 | Storage backend product | unasked | ADR-015 |
| OQ-036 | Volume and latency targets | unasked | Contention verdicts, read model rows (all assumed) |
| OQ-038 | Approve ADR-014 to ADR-018 | unasked | Status of this phase's records |
| OQ-007 | Currency | unasked | `currency` columns |
| OQ-012 | ID-only cross-context references | unasked | Key strategy item 6 |
| OQ-023 | Reservation identity and expiry | unasked | `stock_reservations` key |
| OQ-024 | One payment per attempt | unasked | `payments` clustering key |
| OQ-028 | placeOrder replay by idempotency key | unasked | Conditional `place_order_requests` |
| OQ-003 / OQ-021 | Loyalty scope; Product as an aggregate | unasked | Loyalty tables; catalog events |
