---
title: "Aggregate: StockRecord"
schema_version: 1
phase: "Phase 3: Design"
skill: design-aggregate
generated_at: "2026-11-16T00:00:00Z"
aggregate: "StockRecord"
mode: "auto"
input_files:
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/context-map.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/domain-code-mapping.md
  - reports/01_analysis/data-model-analysis.md
  - reports/04_stories/domain-story-inventory.md
  - work/context.md
---

## ELI5 — the short version

Think of a stock record as a shelf card for one product (an analogy). It shows how many units are
on the shelf and how many are set aside for customers who are paying right now. A unit can be set
aside only if it is really free. When a payment goes through, the units leave the shelf. When it
fails, they go back.

**What it means for you**
- The shop can no longer sell more than it has. Two shoppers racing for the last item cannot both
  get it.
- The shelf count can never drop below zero, and staff cannot set it lower than what is already
  set aside.
- Only the stock desk changes these numbers. Checkout asks it to hold, finalise or release units.

**What you are asked to decide**
- OQ-019: whether each product's hold is saved on its own, or all holds of one order must succeed
  or fail together with the order.
- OQ-023: whether a hold expires if checkout never finishes, and how long it lasts.
- OQ-005: who may change shelf counts.

## Scope

**Bounded context:** BC-2 Inventory (Supporting). **AGG-002.**

A StockRecord is the stock position of exactly one product (T-15). It holds the on-hand quantity
(S-03 meaning a), the reserved quantity and the open reservations of orders. It is the unit of
one reservation: two checkouts that buy different products never contend. Two checkouts that buy
the same product contend on purpose, because that is where overselling is prevented (DEBT-03).

The name `StockRecord` is taken from the glossary term "stock record" (T-15) and the BC-2 canvas.
The redesign's candidate list called it `StockItem (stock record)`, and the code calls it
`Inventory`. Both are aliases for this aggregate.

**Candidates considered and deliberately not made aggregates in BC-2:**

| Candidate | What it is instead | Why |
|-----------|--------------------|-----|
| Reservation | Interior entity of StockRecord | It changes only together with the record's reserved quantity (INV-2). Outsiders hold `orderId`, never a reservation identity |
| Available stock (T-18) | A derived value: onHand − reserved | Computed, never stored (data-model analysis) |

## Boundary

| Member | Kind | Identity / Validation | Notes |
|--------|------|-----------------------|-------|
| StockRecord | root | StockRecordId, one per productId (ADR-008) | `product_id` unique today |
| Reservation | entity | OrderId, local to StockRecord — TBD (OQ-023) | Quantity held for one order's line of this product; removed on commit or release |
| OnHandQuantity | value object | integer >= 0 (BR-17) | Renamed from `quantity` (S-03) |
| ReservedQuantity | value object | integer >= 0; equal to the sum of open reservations | |
| Quantity | value object | integer > 0 (BR-19) | Quantity requested by a reservation |
| productId | reference → Product | ID only; conforms to Catalog's product id (ADR-008) | Product is not modeled as an aggregate (OQ-021) |
| orderId | reference → Order | ID only, the key of each Reservation | |

**Collection bound.** Reservations are open only between `reserveStock` and
`commitReservation` / `releaseReservation`, so the collection is bounded by checkouts in flight.
Without expiry, a crashed checkout leaves its reservation open forever, and the bound then depends
on Ordering always releasing. Expiry is TBD (OQ-023).

## Invariants

| ID | Invariant | Violated by | Enforced |
|----|-----------|-------------|----------|
| INV-1 | onHandQuantity is never negative (BR-17) | commitReservation, setOnHandQuantity | In the root, inside the command's transaction |
| INV-2 | reservedQuantity equals the sum of open reservation quantities and 0 <= reservedQuantity <= onHandQuantity, so available stock is never negative (BR-04, BR-05) | reserveStock, commitReservation, releaseReservation, setOnHandQuantity | In the root. The check and the write share one transaction on one record, which closes the race of DEBT-03 under OCC |
| INV-3 | Every reservation holds a quantity > 0 (BR-19) | reserveStock | In the root, through the `Quantity` value object |

### Examples

| Invariant | Kind | Given | When | Then |
|-----------|------|-------|------|------|
| INV-1 | positive | product 1: onHand 10, reserved 2 (order 1001 ×2) | commitReservation(order 1001) | onHand 8, reserved 0; ReservationCommitted |
| INV-1 | negative | product 1: onHand 10, reserved 0 | setOnHandQuantity(−1) | rejected: negative-on-hand |
| INV-2 | positive | product 1: onHand 10, reserved 7 | reserveStock(order 1002, 3) | reserved 10, available 0; StockReserved |
| INV-2 | negative | product 1: onHand 10, reserved 8 | reserveStock(order 1003, 3) | rejected: insufficient-stock (available 2 < 3); nothing changes |
| INV-2 | negative | product 1: onHand 10, reserved 6 | setOnHandQuantity(5) | rejected: on-hand-below-reserved |
| INV-3 | positive | product 2: onHand 5, reserved 0 | reserveStock(order 1004, 1) | reserved 1; StockReserved |
| INV-3 | negative | product 2: onHand 5, reserved 0 | reserveStock(order 1005, −3) | rejected: invalid-quantity; reserved stays 0 |

The concurrent case from the domain story fits INV-2. Two `reserveStock` calls for the last 2
units of product 1 are two transactions on the same record. Under OCC one commits, and the other
re-reads available 0 and is rejected with insufficient-stock.

## Commands and Events

| Command | Creation | Actor | Guard | Preserves | Emits | Consistency |
|---------|----------|-------|-------|-----------|-------|-------------|
| openStockRecord | yes (factory: productId from ProductRegistered) | Inventory, reacting to Catalog's ProductRegistered (ADR-008) | no stock record exists for the productId | INV-1, INV-2 | none | local — **assumed** (OQ-019) |
| setOnHandQuantity | | Administrator — TBD (OQ-005) | new onHand >= reservedQuantity | INV-1, INV-2 | none | local — **assumed** (OQ-019) |
| reserveStock | | Ordering (ReserveStock, ADR-006) | HasAvailableStock(quantity) | INV-2, INV-3 | StockReserved | local — **assumed** (OQ-019) |
| commitReservation | | Ordering (CommitReservation, after a successful charge, BR-09) | an open reservation exists for the orderId | INV-1, INV-2 | ReservationCommitted | local — **assumed** (OQ-019) |
| releaseReservation | | Ordering (ReleaseReservation, on cancellation) | an open reservation exists for the orderId | INV-2 | ReservationReleased | local — **assumed** (OQ-019) |

**Factory.** `openStockRecord` creates the record with on-hand 0 and reserved 0, as the Inventory
domain story states (step 2). Both invariants hold at birth. The record is created by an
eventually consistent reaction to `ProductRegistered` (ADR-008), so a product can exist briefly
with no stock record. `GetAvailability` treats a missing record as available 0. Because Product
is not modeled, `ProductRegistered` is an orphan event in the catalog (OQ-021).

**Consistency classes — assumed.** No `scalardb-transaction.md` exists. Every command writes one
stock record and defaults to `local`. An order with several lines calls `reserveStock` once per
product, so it writes several StockRecords. Whether those writes are coordinated by Ordering with
release as compensation, batched atomically inside Inventory (which would need `also_writes`
between StockRecords), or joined to a `distributed` transaction with the Order is TBD (OQ-019,
OQ-002).

**Rejection is not an event.** A rejected `reserveStock` commits nothing. `ReservationRejected`,
named in the BC-2 canvas, is the command's error reply (`insufficient-stock`) and is not published
by the aggregate. It is listed under `orphan_events` in the catalog with that reason.

**Event payloads** (IDs and values only). All three are replies to commands Ordering issued, so
they are `internal` in the catalog. They become `published` only if OQ-002 chooses asynchronous
choreography.

| Event | Payload |
|-------|---------|
| StockReserved | productId, orderId, quantity, availableStock |
| ReservationCommitted | productId, orderId, quantity, onHandQuantity |
| ReservationReleased | productId, orderId, quantity, availableStock |

## Specifications

| Specification | Predicate | Used by |
|---------------|-----------|---------|
| HasAvailableStock | onHandQuantity − reservedQuantity >= requested quantity (BR-04) | reserveStock guard, GetAvailability query. It replaces the duplicated check in `OrderService` and `InventoryService` (DEBT-12) |

## Repository

`StockRecordRepository`: lookups `byId` and `byProductId`. It loads the whole aggregate (record
plus open reservations), because INV-2 needs every open reservation. Reads use the
transaction's consistency. One record with its reservations is one OCC scope, and under ScalarDB
one partition keyed by productId (to be fixed by `design-scalardb`). No repository exists for
Reservation.

## Diagram

```mermaid
classDiagram
    class StockRecord {
        <<aggregate root>>
        +StockRecordId id
        +ProductId productId
        +OnHandQuantity onHand
        +ReservedQuantity reserved
        +availableStock()
        +openStockRecord(productId)
        +setOnHandQuantity(quantity)
        +reserveStock(orderId, quantity)
        +commitReservation(orderId)
        +releaseReservation(orderId)
    }
    class Reservation {
        <<entity>>
        +OrderId orderId
        +Quantity quantity
    }
    class OnHandQuantity {
        <<value object>>
        +value
    }
    class ReservedQuantity {
        <<value object>>
        +value
    }
    class Quantity {
        <<value object>>
        +value
    }
    StockRecord "1" *-- "0..*" Reservation : open reservations
    StockRecord --> OnHandQuantity
    StockRecord --> ReservedQuantity
    Reservation --> Quantity
```

## Lifecycle

The root has no lifecycle status. A stock record exists as long as its product. Reservations
have a short lifecycle (open → committed or released, and possibly expired, OQ-023), but they are
removed when they close. `design-state-machine` may model the Reservation lifecycle if OQ-023
adds expiry. It would then be written back here.

## Open Items

- **Consistency classes assumed `local`.** The ownership of multi-record and cross-aggregate
  writes was never asked — TBD (OQ-019), related OQ-002.
- **Reservation identity and expiry** — TBD (OQ-023). Identity is assumed to be the orderId (one
  reservation per order per product). An order that has two lines for the same product would need
  OQ-023's alternative option.
- **Who may set on-hand quantities** — TBD (OQ-005).
- **Ubiquitous-language additions proposed** (rule 7): `StockRecord` (T-15 "stock record", replacing
  `Inventory`), `Reservation` (T-19), `OnHandQuantity` (T-16), `ReservedQuantity` (T-17), `Quantity`,
  and the commands `openStockRecord`, `setOnHandQuantity` (BC-2 canvas `SetOnHandQuantity`),
  `reserveStock`, `commitReservation` (replaces "confirm", S-04), `releaseReservation` (T-21).
- Well-formedness checks 1–7: all pass. `aggregate_manifest.py` exits 0.
