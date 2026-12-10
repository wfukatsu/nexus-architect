---
title: "Context Map — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: redesign
generated_at: "2026-11-16T00:50:00Z"
input_files:
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/domain-analysis.md
  - reports/02_evaluation/unified-improvement-plan.md
  - reports/01_analysis/ubiquitous-language.md
  - work/context.md
---

# Context Map — ec-monolith

## ELI5 — the short version

Think of it as the list of who phones whom in a shop with separate desks (an analogy). Checkout
phones the product list for prices, the stock desk to hold items and the payment desk to take
the money. The stock and payment desks publish a fixed menu of requests, and checkout orders from
that menu. The card company and the mail server speak their own language, so a translator sits
in front of each. Points and e-mail desks just listen for "order confirmed" announcements.

**What it means for you**
- Every desk can change its insides without breaking the others, as long as the menu stays.
- A new card company can be plugged in by changing only the translator.
- No two desks share a ledger; that removes today's biggest source of accidental breakage.
- The one call that still needs care is checkout's hold-charge-commit sequence.

**What you are asked to decide**
- OQ-015: approve or change the relationship choices (ADR-001, ADR-003, ADR-006 to ADR-010).
- OQ-002: whether checkout's hold, charge and commit must succeed or fail together.
- OQ-003: whether the points and e-mail desks exist at all.
- OQ-007: the currency, which shapes the shared money format.

## Target context map

```mermaid
flowchart TB
    ORD["BC-1 Ordering (Core, TBD OQ-009)"]
    INV["BC-2 Inventory (Supporting)"]
    CAT["BC-3 Catalog (Supporting)"]
    PAY["BC-4 Payment (Supporting + Generic)"]
    IDN["BC-5 Identity and Customer (Generic)"]
    NTF["BC-6 Notification (conditional OQ-003)"]
    LOY["BC-7 Loyalty (conditional OQ-003)"]
    FUL["BC-8 Fulfilment (deferred OQ-006)"]
    PSP["Payment service provider (external)"]
    SMTP["Mail server (external)"]

    CAT -->|"R-01 OHS/PL: product + current price (ADR-007)"| ORD
    INV -->|"R-02 Customer-Supplier via OHS: reserve / commit / release (ADR-006)"| ORD
    PAY -->|"R-03 Customer-Supplier via OHS: charge / refund (ADR-001)"| ORD
    IDN -->|"R-04 Conformist: customer id from principal (ADR-003)"| ORD
    CAT -->|"R-05 Conformist: product id, ProductRegistered (ADR-008)"| INV
    ORD -->|"R-06 PL events: OrderPlaced, OrderConfirmed (ADR-004)"| NTF
    ORD -->|"R-07 PL event: OrderConfirmed (ADR-004)"| LOY
    ORD -.->|"R-08 Customer-Supplier + PL, only if separate (ADR-005)"| FUL
    PSP -->|"R-09 ACL: provider API (ADR-009)"| PAY
    SMTP -->|"R-10 ACL: SMTP (ADR-004)"| NTF
```

Arrows point from upstream (U) to downstream (D). OHS = open host service, PL = published
language, ACL = anti-corruption layer. Dashed = deferred. Conditional contexts (BC-6, BC-7) exist
only if OQ-003 answers "in scope".

## Relationships

| # | Upstream | Downstream | Pattern | Messages | Integration style (target) | Consistency | Today | ADR |
|---|----------|------------|---------|----------|----------------------------|-------------|-------|-----|
| R-01 | BC-3 Catalog | BC-1 Ordering | Open Host Service + Published Language | query `GetProductsForCheckout` (id, name, current price, active) | Synchronous query; Ordering copies a snapshot into the order line | Read; snapshot (BR-06) | `ProductRepository.findById` from `OrderService` | ADR-007 |
| R-02 | BC-2 Inventory | BC-1 Ordering | Customer-Supplier via Open Host Service | `ReserveStock`, `CommitReservation`, `ReleaseReservation`, `GetAvailability` | Commands | Strong or compensated — TBD (OQ-002) | `InventoryRepository` read + `InventoryService` calls | ADR-006 |
| R-03 | BC-4 Payment | BC-1 Ordering | Customer-Supplier via Open Host Service | `ChargePayment` (idempotent), `RefundPayment`, `GetPaymentForOrder` | Commands | Strong or compensated — TBD (OQ-002) | `PaymentGateway.charge` + `PaymentRepository.save` from `OrderService` | ADR-001 |
| R-04 | BC-5 Identity & Customer | BC-1 Ordering | Conformist | customer id from the authenticated principal | Token / principal, no call | Read | `Order.user` JPA `@ManyToOne` | ADR-003 |
| R-05 | BC-3 Catalog | BC-2 Inventory | Conformist | `ProductRegistered`, product id | Event creates the stock record | Eventual | `Inventory.productId` (id only), seeded by `DataLoader` | ADR-008 |
| R-06 | BC-1 Ordering | BC-6 Notification | Published Language (domain events) | `OrderPlaced`, `OrderConfirmed` | Asynchronous | Eventual | log stubs in `OrderService` | ADR-004 |
| R-07 | BC-1 Ordering | BC-7 Loyalty | Published Language (domain events) | `OrderConfirmed` (customer id, total) | Asynchronous | Eventual | log stub in `OrderService` | ADR-004 |
| R-08 | BC-1 Ordering | BC-8 Fulfilment | Customer-Supplier + Published Language — only if separate | `OrderConfirmed` → `OrderShipped`, `OrderDelivered` | Asynchronous | Eventual | enum values only | ADR-005 |
| R-09 | Payment service provider | BC-4 Payment | Anti-corruption layer | provider charge / refund API | Adapter behind `PaymentPort` | External | in-process mock `PaymentGateway` | ADR-009 |
| R-10 | Mail server | BC-6 Notification | Anti-corruption layer | SMTP | Adapter behind `NotificationPort` | External | `AppConstants.SMTP_*`, never connected | ADR-004 |

**No Shared Kernel** between business contexts (ADR-010). Money (amount + currency, TBD
(OQ-007)) is part of each context's published language, each context keeping its own value type.

## Current state versus target

```mermaid
flowchart LR
    subgraph Today["Today: one schema, one transaction"]
        OS["OrderService"] --> R1[("users")]
        OS --> R2[("products")]
        OS --> R3[("inventory")]
        OS --> R4[("payments")]
        OS --> R5[("orders")]
    end
    subgraph Target["Target: each context owns its data"]
        T1["BC-1 Ordering"] --> D1[("orders, order lines")]
        T1 -->|"OHS"| T2["BC-2 Inventory"] --> D2[("stock records")]
        T1 -->|"OHS"| T4["BC-4 Payment"] --> D4[("payments")]
        T1 -->|"OHS/PL"| T3["BC-3 Catalog"] --> D3[("products")]
    end
```

The present relationship between every pair touched by checkout is a shared database ("shared
kernel by accident", DEBT-02, DEBT-04). Every target relationship replaces a repository call
with a published contract.

## Cross-context consistency hotspot

R-02 and R-03 together form the place-order pipeline (reserve → charge → commit, release or
refund on failure). The map holds for every consistency option; only the integration style of
R-02 / R-03 changes. The mechanism — one distributed transaction (ScalarDB is enabled for this
project), compensation, or mixed — is TBD (OQ-002) and is decided by `design-microservices` and
`design-scalardb`, not here.

## Vocabulary at the boundaries

| Term | BC-1 Ordering | BC-2 Inventory | BC-3 Catalog | BC-4 Payment | BC-5 Identity & Customer |
|------|---------------|----------------|--------------|--------------|---------------------------|
| quantity (S-03) | units ordered | on-hand quantity | — | — | — |
| confirm (S-04) | order paid (CONFIRMED) | commit reservation | — | — | — |
| price | unit price (snapshot) | — | current price | amount charged (S-07) | — |
| buyer (S-01) | customer — TBD (OQ-004) | — | — | payer | account / customer — TBD (OQ-004) |
| place order (S-05) | the whole checkout operation | — | — | — | — |

## Decisions recorded

| ADR | Decision | Status |
|-----|----------|--------|
| ADR-001 | Payment owns its record; Customer-Supplier via OHS to Ordering | proposed (OQ-015) |
| ADR-002 | Split `User` into Account and Customer | proposed (OQ-004) |
| ADR-003 | Ordering conforms to Identity's customer id | proposed (OQ-015) |
| ADR-004 | Loyalty and Notification as event-fed contexts | proposed (OQ-003) |
| ADR-005 | Fulfilment folded into Ordering until OQ-006 | proposed (OQ-006) |
| ADR-006 | Inventory as supplier via OHS commands | proposed (OQ-015) |
| ADR-007 | Catalog as OHS with published language | proposed (OQ-015) |
| ADR-008 | Inventory conforms to Catalog's product id | proposed (OQ-015) |
| ADR-009 | ACL in front of the payment service provider | proposed (OQ-015) |
| ADR-010 | No Shared Kernel; Money per context | proposed (OQ-007, OQ-015) |
