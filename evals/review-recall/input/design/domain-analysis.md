---
title: "Domain Analysis — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: map-domains
generated_at: "2026-11-15T22:02:30Z"
input_files:
  - reports/01_analysis/system-overview.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/actors-roles-permissions.md
  - reports/01_analysis/domain-code-mapping.md
  - reports/before/ec-monolith/codebase-structure.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/ddd-readiness.md
  - src/main/java/com/example/ec/order/OrderService.java
  - work/context.md
---

# Domain Analysis — ec-monolith

## ELI5 — the short version

Think of it as sorting the shop's departments by how much they make the shop special (an analogy):
the checkout counter is where the shop wins or loses customers, so it gets the most care; the
shelves, the price list and the card machine are needed but ordinary; the front-door key system and
the mail room are things any shop can buy off the shelf. Today one clerk runs every department and
they all write in one ledger, so the map also says which department should talk to which, and how.

**What it means for you**
- Checkout (placing orders) is treated as the heart of the business and gets the most design effort.
- Stock, the product list and card payments become their own departments that checkout asks for help.
- Sign-in and e-mail can use standard products instead of custom code.
- Points and shipping only become departments if you decide they are real features.
- Splitting the shared ledger means deciding how a failed card payment is undone.

**What you are asked to decide**
- OQ-009: which part of the shop is what makes it special (checkout is assumed until you say otherwise).
- OQ-002: whether order, stock and payment must succeed or fail together once separated.
- OQ-003: whether points and notifications become real features.
- OQ-006: whether shipping is in scope and who does it.
- OQ-004: whether the buyer is called "Customer" or "User".

## Scope and inputs

This analysis settles the classification that `domain-code-mapping.md` §"Candidate bounded
contexts" left open. It is based on the five business packages (`user`, `catalog`, `inventory`,
`order`, `payment`), the two stub areas inside `OrderService` (loyalty, notification), the implied
fulfilment area (`OrderStatus.SHIPPED` / `DELIVERED`), the 19 business rules BR-01–BR-19 and the
debt items DEBT-01–DEBT-12. No requirement documents exist (legacy path), so business strategy is
inferred from the code and README; where strategy cannot be inferred, the item carries an open
question.

## 1. Subdomain classification

### 1.1 Classification

| Subdomain | Type | Bounded context (candidate) | Rationale | Evidence | Confidence |
|-----------|------|-----------------------------|-----------|----------|------------|
| Ordering (checkout, order lifecycle, order history) | **Core** — assumed, TBD (OQ-009) | Ordering | The only end-to-end business flow; owns the richest rules (BR-04, BR-06–BR-10, BR-18); the place where a B2C shop competes on conversion and reliability | `OrderService.placeOrder` (`OrderService.java:62-182`); F-08–F-10 | Medium — no strategy document; confirm via OQ-009 |
| Inventory (stock position, reservation, deduction, release) | **Supporting** | Inventory | Shop-specific rules (reserve-then-confirm, available = on-hand − reserved) but not a differentiator on its own; promoted to Core if the availability promise is the differentiator (OQ-009) | `InventoryService.java:20-38`, `Inventory.getAvailable()`; BR-04, BR-05, BR-17 | Medium |
| Catalog (products, price, category, active flag, search) | **Supporting** | Catalog | Necessary and shop-specific (what is sold, at what price), but simple CRUD plus search; no merchandising logic | `ProductService`, `Product`; F-04–F-07, BR-03, BR-16 | High |
| Payment (payment record, charge, refund) | **Supporting** (record and policy) + **Generic** (gateway) | Payment | Payment-state handling and compensation (refund) are shop policy; charging a card is a commodity provided by a payment service provider | `Payment`, `PaymentGateway.charge` (mock); BR-10, BR-11; `PaymentStatus.REFUNDED` unused | High |
| Identity & Access (accounts, credentials, roles) | **Generic** | Identity | Registration, login and role assignment are commodity; best served by a standard identity provider. The buyer profile (name, e-mail as contact) splits off into Customer — naming TBD (OQ-004) | `UserService`, `User`, `SecurityConfig`; BR-01, BR-02, BR-14, BR-15 | High |
| Notification (order confirmation e-mail, admin notice) | **Generic** — conditional, TBD (OQ-003) | Notification | Message delivery is commodity (SMTP / mail service); exists today only as log statements | `sendOrderConfirmationEmail`, `notifyAdmin` (`OrderService.java:175-178`); BR-13 | High for type, scope TBD |
| Loyalty (points per order) | **Supporting** — conditional, TBD (OQ-003) | Loyalty | A shop-specific earning rule (BR-12) but a single formula today; promoted to Core only if retention is the strategy (OQ-009) | `OrderService.java:170`; T-40 | Low — stub only |
| Fulfilment (shipping, delivery) | **Supporting** — conditional, TBD (OQ-006) | Fulfilment | Implied by the order status enum; no actor, endpoint or data | `Order.OrderStatus.SHIPPED`, `DELIVERED`; ACT-07 | Low — not implemented |
| Configuration / seeding | — (technical, not a subdomain) | none | `SecurityConfig`, `DataLoader`, `AppConstants` are infrastructure | `config` package | High |

### 1.2 Core domain chart

Position = business differentiation (x) versus model complexity (y), estimated from rule count
and behaviour in the current code.

```mermaid
quadrantChart
    title "Subdomain positioning (current evidence)"
    x-axis "Low differentiation" --> "High differentiation"
    y-axis "Low model complexity" --> "High model complexity"
    quadrant-1 "Core"
    quadrant-2 "Complex supporting"
    quadrant-3 "Generic"
    quadrant-4 "Simple supporting"
    "Ordering": [0.80, 0.80]
    "Inventory": [0.55, 0.62]
    "Payment": [0.35, 0.55]
    "Catalog": [0.55, 0.30]
    "Loyalty": [0.58, 0.20]
    "Fulfilment": [0.50, 0.45]
    "Identity": [0.15, 0.35]
    "Notification": [0.10, 0.12]
```

### 1.3 Investment implications

| Type | Subdomains | Recommended strategy |
|------|-----------|----------------------|
| Core | Ordering | Rich domain model (Order aggregate owning status transitions BR-18, total BR-07, positive quantity BR-19); in-house team; first target for tests (DEBT-05) and decomposition of the God service (DEBT-01) |
| Supporting | Inventory, Catalog, Payment (record), Loyalty, Fulfilment | Simple but correct models; in-house, lower ceremony; Inventory needs concurrency-safe reservation (DEBT-03, BR-17) |
| Generic | Identity, Payment gateway, Notification | Buy or adopt: standard identity provider / Spring Security with role checks; a real payment service provider behind an anti-corruption layer; a mail service |

## 2. Business structure type

### 2.1 Per area

| Area | Structure type | Why | Evidence |
|------|----------------|-----|----------|
| Checkout (Ordering → Inventory → Payment → Inventory → Loyalty / Notification) | **Pipeline** | Fixed, ordered steps, each consuming the previous step's output: validate cart → reserve → create order (PENDING) → charge → record payment → CONFIRMED → deduct stock → points → notify | `OrderService.placeOrder` steps 1–10 |
| Order lifecycle beyond checkout (ship, deliver, cancel, refund) | **Pipeline** (state progression) — TBD (OQ-006) | Linear status chain PENDING → CONFIRMED → SHIPPED → DELIVERED with CANCELLED branch | `Order.OrderStatus`; BR-18 |
| Catalog and stock position | **Blackboard** | Shared reference state read by many consumers (browsing, search, checkout price snapshot, stock check) and written by few (product registration, stock maintenance) | `ProductRepository` read from `OrderService.java:90`; `InventoryRepository` read from `OrderService.java:81` |
| Registration and sign-in | **Dialogue** (minimal) | Request/response exchange with the actor; no multi-step negotiation | `UserService.register`, HTTP Basic |

### 2.2 Overall

**Hybrid, Pipeline-dominant.** The value-creating flow is a pipeline (checkout), supported by
blackboard-style shared reference data (catalog, stock). There is no collaborative or negotiation
flow (no Dialogue beyond request/response). Consequence for the target: the checkout pipeline is
the natural place for an orchestrated multi-step process (a sequence of steps that can each be
undone, or one distributed transaction — TBD (OQ-002)), while catalog and stock should be exposed
as query-friendly published interfaces.

```mermaid
flowchart LR
    subgraph Pipeline["Checkout pipeline (Ordering orchestrates)"]
        S1["Validate cart"] --> S2["Reserve stock"]
        S2 --> S3["Create order PENDING"]
        S3 --> S4["Charge card"]
        S4 --> S5["Record payment"]
        S5 --> S6["Order CONFIRMED"]
        S6 --> S7["Deduct stock"]
        S7 --> S8["Award points (OQ-003)"]
        S7 --> S9["Notify (OQ-003)"]
        S6 -.-> S10["Ship / deliver (OQ-006)"]
    end
    subgraph Blackboard["Shared reference state"]
        CAT[("Catalog: product, price")]
        INV[("Inventory: on-hand, reserved")]
    end
    S1 -.->|"read price"| CAT
    S1 -.->|"read available"| INV
    S2 -->|"write reserved"| INV
    S7 -->|"write on-hand"| INV
```

## 3. Microservice boundary classification

| Bounded context | Boundary type | Owns (data) | Responsibilities | Current code | Notes |
|-----------------|---------------|-------------|------------------|--------------|-------|
| Ordering | **Process** | `orders`, `order_items` | Place order, order lifecycle, order history; orchestrates the checkout pipeline | `order` package | Must stop reading other contexts' repositories (DEBT-04); acting customer from the principal, not the body (SEC-06) |
| Fulfilment | **Process** — conditional (OQ-006) | shipments (new) | Ship, deliver, track | none | Could be folded into Ordering as status transitions if no separate actor/system |
| Inventory | **Master** (stock master with reservation commands) | `inventory` | Stock position per product; reserve / confirm (rename: commit reservation, S-04) / release; stock maintenance | `inventory` package | Has transactional behaviour, not pure reference data; race-prone today (DEBT-03) |
| Catalog | **Master** | `products` | Product registration, update, deactivation, listing, search; current price | `catalog` package | Price is published to Ordering for snapshot (BR-06); registration admin-only TBD (OQ-005) |
| Customer / Identity | **Master** (customer profile) + **Supporting** (authentication) | `users` | Accounts, credentials, roles; buyer profile | `user` package | Naming TBD (OQ-004); authentication likely delegated to an identity provider |
| Payment | **Integration** | `payments` | Charge via payment service provider, payment record, refund | `payment` package | Wraps the external provider behind an anti-corruption layer; the API key moves out of code (SEC-03, OQ-001) |
| Notification | **Supporting** / **Integration** — conditional (OQ-003) | message log (new) | Order confirmation e-mail, admin notice | log stubs in `OrderService` | Adapter to the mail server (ACT-05) |
| Loyalty | **Supporting** — conditional (OQ-003) | points ledger (new) | Award points on confirmed orders (BR-12) | log stub in `OrderService` | Unit depends on currency (OQ-007) |

Summary: 1 Process (Ordering) + 1 conditional Process (Fulfilment), 3 Master (Catalog, Inventory,
Customer/Identity), 1 Integration (Payment), 2 conditional Supporting (Notification, Loyalty).

## 4. Bounded context relationships

### 4.1 Current state (as implemented)

All five packages share one MySQL schema and one local transaction; `OrderService` reads and writes
four other areas' repositories directly. The current relationship between every pair touched by
checkout is therefore a **shared database / shared kernel by accident**, with Ordering as the hub
(DEBT-02, DEBT-04).

| From (caller) | To | Mechanism today | Coupling |
|---------------|----|-----------------|----------|
| Ordering | Inventory | `InventoryRepository.findByProductId` (direct read) + `InventoryService.reserve/confirm` | High — repository and service |
| Ordering | Catalog | `ProductRepository.findById` (price, name) | Medium — direct repository read |
| Ordering | Payment | `PaymentGateway.charge` + `PaymentRepository.save` | High — writes Payment's table |
| Ordering | Identity | `UserRepository.findById`; `Order.user` JPA `@ManyToOne` | High — object association across contexts |
| Inventory | Catalog | `Inventory.productId` (id only) | Low |
| Payment | Ordering | `Payment.orderId` (id only) | Low |

### 4.2 Target context map

```mermaid
flowchart TB
    ORD["Ordering (Core, Process)"]
    INV["Inventory (Supporting, Master)"]
    CAT["Catalog (Supporting, Master)"]
    PAY["Payment (Supporting, Integration)"]
    IDN["Customer / Identity (Generic, Master)"]
    NTF["Notification (Generic, conditional OQ-003)"]
    LOY["Loyalty (Supporting, conditional OQ-003)"]
    FUL["Fulfilment (Supporting, conditional OQ-006)"]
    PSP["Payment service provider (external)"]
    SMTP["Mail server (external)"]

    CAT -->|"U: OHS/PL product and price query; D: Ordering"| ORD
    INV -->|"U: OHS reserve / commit / release; D: Ordering (Customer-Supplier)"| ORD
    PAY -->|"U: OHS charge / refund; D: Ordering (Customer-Supplier)"| ORD
    IDN -->|"U: customer id from principal; D: Ordering (Conformist)"| ORD
    CAT -->|"U: product id; D: Inventory (Conformist)"| INV
    ORD -->|"U: PL OrderConfirmed event; D: Loyalty"| LOY
    ORD -->|"U: PL OrderPlaced / OrderConfirmed events; D: Notification"| NTF
    ORD -->|"U: PL OrderConfirmed event; D: Fulfilment (Customer-Supplier)"| FUL
    PSP -->|"U: provider API; D: Payment via ACL"| PAY
    SMTP -->|"U: SMTP; D: Notification via ACL"| NTF
```

U = upstream, D = downstream, OHS = open host service, PL = published language, ACL =
anti-corruption layer.

### 4.3 Relationship table

| # | Upstream | Downstream | Pattern | Integration style (target) | Consistency need | Rationale / evidence |
|---|----------|------------|---------|----------------------------|------------------|----------------------|
| R-01 | Catalog | Ordering | Open Host Service + Published Language | Synchronous query (product name, current price, active) at checkout | Read; snapshot copied into order line (BR-06) | `OrderService.java:90-97`; must also reject inactive products (BR-03 gap) |
| R-02 | Inventory | Ordering | Customer-Supplier (Ordering is customer) via Open Host Service | Commands reserve / commit / release | Strong or compensated — TBD (OQ-002) | `OrderService.java:107, 166`; release is missing on payment failure (DEBT-02) |
| R-03 | Payment | Ordering | Customer-Supplier via Open Host Service | Command charge (idempotent) / refund | Strong or compensated — TBD (OQ-002) | `OrderService.java:135-156`; Payment must own its own record (misplaced today) |
| R-04 | Customer / Identity | Ordering | Conformist | Customer id taken from the authenticated principal; no object association | Read | Replaces `Order.user` JPA association; fixes SEC-06 / G-04 |
| R-05 | Catalog | Inventory | Conformist | Product id reference; stock record created when a product is registered | Eventual | `Inventory.productId` unique |
| R-06 | Ordering | Notification | Published Language (domain events) | Asynchronous: OrderPlaced, OrderConfirmed | Eventual | `OrderService.java:175-178`; conditional on OQ-003 |
| R-07 | Ordering | Loyalty | Published Language (domain events) | Asynchronous: OrderConfirmed (total amount, customer id) | Eventual | `OrderService.java:170`; conditional on OQ-003; unit per OQ-007 |
| R-08 | Ordering | Fulfilment | Customer-Supplier + Published Language | Asynchronous: OrderConfirmed → shipment; shipment events back to Ordering status | Eventual | `OrderStatus.SHIPPED/DELIVERED`; conditional on OQ-006 |
| R-09 | Payment service provider | Payment | Anti-corruption layer | Provider adapter (replace in-process mock) | External | `PaymentGateway` (mock, `4242` rule BR-11 is test-double behaviour) |
| R-10 | Mail server | Notification | Anti-corruption layer | Mail adapter | External | `AppConstants.SMTP_*` (never connected) |

No Shared Kernel is recommended between business contexts. A small shared **Money** value type
(amount + currency) is the only candidate, and its shape depends on OQ-007.

### 4.4 Cross-context transaction hotspot

The single checkout transaction spans Ordering, Inventory and Payment (R-02, R-03). Once those
contexts own separate data, this is the one place where the consistency choice matters:

| Option | Effect on the map |
|--------|-------------------|
| Strict atomicity | R-02 and R-03 run in one distributed transaction (ScalarDB is enabled for this project) |
| Compensation | Ordering orchestrates: reserve → charge → commit; on decline, release reservation and record CANCELLED; refund on later failure |
| Mixed | Order + stock atomic, payment compensated |

Decision: TBD (OQ-002). The map above holds for every option; only the integration style of R-02 / R-03 changes.

## 5. Ubiquitous-language boundaries

Terms that change meaning across the proposed contexts (from `ubiquitous-language.md`):

| Term | Ordering | Inventory | Catalog | Payment | Resolution |
|------|----------|-----------|---------|---------|------------|
| quantity (S-03) | Units ordered | On-hand units | — | — | Inventory uses "on-hand quantity" |
| confirm (S-04) | Order paid (CONFIRMED) | Deduct reserved stock | — | — | Inventory uses "commit reservation" |
| price | Unit price snapshot (immutable) | — | Current price (mutable) | Amount charged | Separate names per context |
| customer / user (S-01) | Buyer — TBD (OQ-004) | — | — | Payer | Identity keeps "account" |

## 6. Findings that feed redesign

| # | Finding | Next skill |
|---|---------|-----------|
| MD-01 | Ordering is the Process context and the only Core candidate; the God service (DEBT-01) splits along R-01–R-08 | redesign, design-aggregate |
| MD-02 | Payment is an Integration context and must own its record; Ordering must not write `payments` | redesign, design-microservices |
| MD-03 | Inventory is a Master context with commands; reservation must be concurrency-safe (DEBT-03, BR-17) | design-aggregate, design-scalardb |
| MD-04 | `Order.user` object association crosses a context boundary; replace with customer id (R-04) | redesign, design-aggregate |
| MD-05 | Loyalty, Notification and Fulfilment are conditional contexts; their existence waits on OQ-003 / OQ-006 | redesign |
| MD-06 | The checkout transaction is the single cross-context consistency hotspot (OQ-002) | design-scalardb, design-state-machine |
| MD-07 | Core classification rests on inference, not on a stated strategy (OQ-009) | redesign |

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-002 | Must order, stock reservation and payment be atomic once split, or is compensation acceptable? | unasked |
| OQ-003 | Are loyalty points and notifications in scope as features? | unasked |
| OQ-004 | Should the buyer be called "Customer" or "User" in the target model? | unasked |
| OQ-005 | Is registering a product restricted to administrators? | unasked |
| OQ-006 | Are shipping and delivery in scope, and which actor performs them? | unasked |
| OQ-007 | In which currency are prices, totals and points expressed? | unasked |
| OQ-009 | Which subdomain is the core domain that deserves the most investment? | unasked |
