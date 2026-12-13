---
title: "Target Microservice Architecture — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-microservices
generated_at: "2026-11-15T22:35:00Z"
input_files:
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/context-map.md
  - reports/03_design/domain-event-catalog.json
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/aggregates/aggregate-order.md
  - reports/03_design/aggregates/aggregate-stock-record.md
  - reports/03_design/aggregates/aggregate-payment.md
  - reports/04_stories/domain-story-catalog.md
  - reports/02_evaluation/unified-improvement-plan.md
  - reports/02_evaluation/mmi-by-module.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/01_analysis/domain-code-mapping.md
  - work/context.md
---

# Target Microservice Architecture — ec-monolith

## ELI5 — the short version

Think of one clerk who does everything being replaced by five desks with their own ledgers (an
analogy). Checkout, stock, the product list, card payments and customer profiles each
become a separate service; logins move to a standard login system. When a customer pays, the
checkout desk holds the items, the payment desk asks the card company, and then all three desks
write the result together in one go, so a paid order always has its items and its payment record.
Points and e-mails listen for announcements and never slow checkout down.

**What it means for you**
- An order is never half-done: items held, payment recorded and order confirmed are written
  together, or not at all.
- A declined card leaves a record of the attempt and a cancelled order instead of vanishing.
- A late card-company answer is finished by a background check, not by hand.
- The product list and stock move out first because they carry the least risk.

**What you are asked to decide**
- OQ-025: approve the service split, the checkout mechanism and the integration style (ADR-011 to ADR-013).
- OQ-026: whether the licensed ScalarDB Cluster (version 3.19 or later) is available; without it, checkout falls back to a chain of steps that can each be undone.
- OQ-002: whether checkout must stay all-or-nothing once split.
- OQ-003 and OQ-006: whether the points, e-mail and shipping services exist at all.

## Scope and inputs

- Legacy path, no `reports/03_domain/architecture.md` (no product run): the architecture is derived
  from the eight bounded contexts BC-1 … BC-8 of `bounded-contexts-redesign.md`, the relationships
  R-01 … R-10 of `context-map.md`, the three aggregates AGG-001 Order, AGG-002 StockRecord,
  AGG-003 Payment, and the improvement plan items S1 … S8.
- No learned rules apply (`learned_rules.py list scope=design-microservices` returned none).
- ScalarDB is enabled for this project. Edition and version are not pinned — TBD (OQ-026); this
  document designs for ScalarDB Cluster 3.19+ and names the fallback.
- Decisions of this phase are recorded as ADR-011 (service split), ADR-012 (cross-service
  transaction mechanism) and ADR-013 (synchronous vs. event-driven per edge), all `proposed`
  pending OQ-025 (and OQ-002 / OQ-026 for ADR-012). The redesign decisions ADR-001 … ADR-010 are
  taken as the working assumption (OQ-015).

## Service catalog

| Service | Bounded context | Classification | Responsibility | Owns (data) | Exposes | Legacy source | Status | ADR |
|---------|-----------------|----------------|----------------|-------------|---------|---------------|--------|-----|
| `order-service` | BC-1 Ordering (+ BC-8 transitions, ADR-005) | Process | Place order pipeline (orchestrates checkout global transactions), order lifecycle PENDING / CONFIRMED / CANCELLED (/ SHIPPED / DELIVERED TBD (OQ-006)), order history | ScalarDB namespace `ordering`: orders, order lines, outbox | REST `PlaceOrder`, `GetMyOrders`, `GetOrder`, admin lifecycle commands; events `OrderPlaced`, `OrderConfirmed` | `com.example.ec.order` (`OrderService`, `Order`, `OrderItem`, `OrderController`) | Target | ADR-011, ADR-012 |
| `inventory-service` | BC-2 Inventory | Process (branch participant in checkout; master-with-commands for administrators) | Sole writer of on-hand and reserved quantity; reserve / commit / release; stock maintenance | ScalarDB namespace `inventory`: stock records, reservations, processed-event keys | Commands `ReserveStock`, `CommitReservation`, `ReleaseReservation` (aggregate commands reserveStock / commitReservation / releaseReservation), a stock-return command only if OQ-017 allows cancellation after confirmation (new — design-aggregate to add), query `GetAvailability`, admin `SetOnHandQuantity` (permission TBD (OQ-005)) | `com.example.ec.inventory` | Target | ADR-011, ADR-012 |
| `payment-service` | BC-4 Payment | Process (branch participant) + Integration (provider ACL inside) | Payment record of every attempt; charge and refund through the provider adapter; reconciliation of `PENDING` payments | ScalarDB namespace `payment`: payments | Commands `ChargePayment` (idempotency key `orderId`; aggregate commands chargePayment, then approveCharge / declineCharge on the provider's answer), `RefundPayment` (refundPayment), query `GetPaymentForOrder` | `com.example.ec.payment` + payment write in `OrderService` | Target | ADR-001, ADR-009, ADR-012 |
| `catalog-service` | BC-3 Catalog | Master | Product registration, update, deactivation, listing, parameterized search | ScalarDB namespace `catalog` (or plain store — design-scalardb decides): products, outbox | Queries `ListProducts`, `SearchProducts`, `GetProduct`, `GetProductsForCheckout`; admin commands (TBD (OQ-005)); event `ProductRegistered` (orphan, OQ-021) | `com.example.ec.catalog` | Target | ADR-007, ADR-011 |
| `customer-service` | BC-5 Customer (profile) — naming TBD (OQ-004) | Supporting | Buyer profile (name, contact e-mail); registration flow on top of the identity provider | Own namespace `customer` | `Register`, profile queries | `com.example.ec.user` (`User` profile fields, `UserService.register`) | Target | ADR-002, ADR-011 |
| Identity provider (standard product, e.g. an OIDC server) | BC-5 Identity (account) | Supporting (generic, bought) | Accounts, salted password hashes, roles CUSTOMER / ADMIN, JWT issuance | Its own store (not ScalarDB) | OIDC / OAuth 2.0 tokens carrying customer id and role | `com.example.ec.user` (`User` credentials, role), `config.SecurityConfig` | Target | ADR-002, ADR-003, ADR-011 |
| `notification-service` | BC-6 Notification | Supporting / Integration (mail ACL) | Order confirmation and admin new-order notices | Own store: processed-event keys, message log | Consumes `OrderPlaced`, `OrderConfirmed` | log stubs in `OrderService` | Conditional TBD (OQ-003) | ADR-004, ADR-011 |
| `loyalty-service` | BC-7 Loyalty | Supporting | Award ⌊total ÷ 100⌋ points per confirmed order, once (BR-12, unit TBD (OQ-007)) | Own namespace `loyalty`: points accounts, entries, processed-event keys | Consumes `OrderConfirmed`; query balance | log stub in `OrderService` | Conditional TBD (OQ-003) | ADR-004, ADR-011 |
| API gateway | — (platform) | Supporting | Routing (strangler façade during migration), JWT validation, rate limiting | — | Public REST entry point | — | Target | ADR-011 |
| Outbox relay + message broker | — (platform) | Supporting | Relays outbox rows to the broker, at-least-once | Broker topics | Topics per published event | — | Target | ADR-013 |

`config` (`SecurityConfig`, `DataLoader`, `AppConstants`) is not a service: security moves to the
gateway and the identity provider, seed data to per-service migrations, secrets to a secret store
(SEC-03, OQ-001). Fulfilment (BC-8) has no service until OQ-006 (ADR-005).

### Classification summary

| Class | Services |
|-------|----------|
| Process | `order-service`, `inventory-service`, `payment-service` |
| Master | `catalog-service` |
| Integration | provider ACL inside `payment-service`; mail ACL inside `notification-service` (conditional) |
| Supporting | identity provider, `customer-service`, `notification-service` (conditional), `loyalty-service` (conditional), API gateway, outbox relay / broker |

Granularity rationale (ADR-011): one service per confirmed bounded context; no finer split, since
no team, load or isolation requirement asks for one, and each extra service would add a hop
inside checkout.

## Architecture diagram

```mermaid
flowchart TB
    Buyer["Buyer / Administrator"]
    GW["API gateway"]
    IDP["Identity provider (OIDC)"]
    subgraph Services["Services"]
        ORD["order-service (Process)"]
        INV["inventory-service (Process)"]
        PAY["payment-service (Process + provider ACL)"]
        CAT["catalog-service (Master)"]
        CUS["customer-service (Supporting)"]
        NTF["notification-service (conditional OQ-003)"]
        LOY["loyalty-service (conditional OQ-003)"]
    end
    SDB[("ScalarDB Cluster: namespaces ordering, inventory, payment, catalog, customer, loyalty")]
    BRK[["Message broker (via outbox relay)"]]
    PSP["Payment service provider (external)"]
    SMTP["Mail server (external)"]

    Buyer --> GW
    GW -->|"JWT validation"| IDP
    GW --> ORD
    GW --> CAT
    GW --> INV
    GW --> CUS
    ORD -->|"sync query GetProductsForCheckout"| CAT
    ORD -->|"sync commands, global tx branch"| INV
    ORD -->|"sync commands, global tx branch"| PAY
    PAY -->|"ACL, idempotency key orderId"| PSP
    ORD --> SDB
    INV --> SDB
    PAY --> SDB
    CAT --> SDB
    CUS --> SDB
    ORD -->|"outbox: OrderPlaced, OrderConfirmed"| BRK
    CAT -->|"outbox: ProductRegistered (OQ-021)"| BRK
    BRK --> NTF
    BRK --> LOY
    BRK --> INV
    NTF -->|"ACL"| SMTP
    LOY --> SDB
```

## Communication patterns per edge

Decided in ADR-013.

| Edge | From → to | Style | Contract | Consistency | ADR |
|------|-----------|-------|----------|-------------|-----|
| R-01 | order-service → catalog-service | Synchronous query, outside the transaction | `GetProductsForCheckout(productIds)` → id, name, current price, active | Read; price snapshot copied into order line (BR-06); inactive product rejected (BR-03) | ADR-007, ADR-013 |
| R-02 | order-service → inventory-service | Synchronous commands carrying the global transaction id | `ReserveStock`, `CommitReservation`, `ReleaseReservation` (+ stock return if OQ-017) | Atomic (ScalarDB global transaction branch) | ADR-006, ADR-012 |
| R-03 | order-service → payment-service | Synchronous commands carrying the global transaction id | `ChargePayment` (key `orderId`), `RefundPayment`, `GetPaymentForOrder` | Atomic for the payment record; the provider call is outside | ADR-001, ADR-012 |
| R-04 | identity provider → all | Token, no call | JWT `sub` = customer id, role claim | Read | ADR-003, ADR-013 |
| R-05 | catalog-service → inventory-service | Event via outbox | `ProductRegistered` (orphan until OQ-021) → open stock record | Eventual | ADR-008, ADR-013 |
| R-06 | order-service → notification-service | Event via outbox | `OrderPlaced`, `OrderConfirmed` | Eventual, at-least-once, idempotent | ADR-004, ADR-013 |
| R-07 | order-service → loyalty-service | Event via outbox | `OrderConfirmed` | Eventual, at-least-once, idempotent | ADR-004, ADR-013 |
| R-08 | order-service → Fulfilment | Event (deferred, OQ-006) | `OrderConfirmed` | Eventual | ADR-005 |
| R-09 | payment provider → payment-service | Anti-corruption layer (in-process adapter) | Provider charge / refund / status API | External | ADR-009 |
| R-10 | mail server → notification-service | Anti-corruption layer | SMTP | External | ADR-004 |

Timeouts, retries and error mapping per call are design-api's (RFC 9457 errors; idempotency per
operation).

## Cross-service transactions and their mechanism

Every operation that writes in more than one service, with the mechanism it uses (ADR-012,
@rules/scalardb/scalardb-cross-service-transactions.md). "Global tx" = ScalarDB Microservice Transaction API in the
**shared-cluster pattern** (one ScalarDB Cluster, `transaction_coordinator.enabled=false`,
one-phase application code; order-service begins and commits, the other services run branches).

| # | Transaction | Services written | Mechanism | Notes |
|---|-------------|------------------|-----------|-------|
| T1 | Checkout — reserve (TX-A) | order (`placeOrder` → Order `PENDING`), inventory (`reserveStock` per line), payment (`chargePayment` → Payment `PENDING`) | Global tx, shared-cluster one-phase commit | Insufficient stock on any line rolls back all; no compensation |
| T2 | Checkout — provider charge | payment-service → external provider | **No transaction** (external call), idempotency key `orderId` | Between T1 and T3; crash recovery by T4 |
| T3 | Checkout — settle (TX-B) | order (`confirm` / `cancel` + outbox row), inventory (`commitReservation` / `releaseReservation`), payment (`approveCharge` → SUCCESS / `declineCharge` → FAILED) | Global tx, shared-cluster one-phase commit | Failed attempt and cancelled order persist (OQ-013 recommended); retried as a whole on conflict |
| T4 | Payment reconciliation | same as T3 | Reconciler in payment-service asks provider status by key, then runs T3 | Covers a crash between T2 and T3; refund only if an approved charge cannot be settled (e.g. reservation expired, OQ-023) |
| T5 | Cancel after confirmation (OQ-017, if allowed) | order (`cancel` from CONFIRMED), inventory (stock return) | Global tx, shared-cluster one-phase commit, then provider refund (external) and a local `refundPayment` (SUCCESS → REFUNDED) | Who may cancel: TBD (OQ-017). CONFIRMED → CANCELLED and the stock-return command are **new, conditional on OQ-017**, for design-aggregate / design-state-machine to add |
| T6 | Product registration → stock record | catalog, then inventory | Local transaction in catalog (product + outbox), event, local transaction in inventory | Eventual; idempotent on product id |
| T7 | Points award / notification | loyalty or notification | Local transaction in the consumer, fed by `OrderConfirmed` / `OrderPlaced` | Eventual; never fails an order (BR-13) |
| T8 | Ship / deliver | order only | Local transaction | Single service while Fulfilment is folded (ADR-005) |

Fallback if OQ-026 answers "Community, no Cluster" or OQ-002 answers "eventual consistency": T1
and T3 become a ScalarDB Saga (3.20 GA, @rules/scalardb/scalardb-saga-patterns.md) with
`ReleaseReservation` and `RefundPayment` as compensations — matching the recommended answers of
OQ-018 … OQ-020 — and ADR-012 is superseded. The application-driven 2PC interface is not used
(deprecated as of 3.19, absent from Core 3.20.0).

### Checkout sequence

```mermaid
sequenceDiagram
    participant C as Buyer
    participant O as order-service
    participant K as catalog-service
    participant I as inventory-service
    participant P as payment-service
    participant X as Payment provider
    C->>O: PlaceOrder(lines)
    O->>K: GetProductsForCheckout(productIds)
    K-->>O: prices, active flags
    Note over O,P: TX-A global transaction (shared cluster)
    O->>O: begin, branch: Order PENDING
    O->>I: ReserveStock(txId, lines)
    I-->>O: branch SUCCESS or insufficient-stock
    O->>P: ChargePayment branch(txId): chargePayment, Payment PENDING
    P-->>O: branch SUCCESS
    O->>O: commit TX-A
    O->>P: ChargePayment provider call(orderId)
    P->>X: charge(idempotency key = orderId)
    X-->>P: approved or declined
    P-->>O: result
    Note over O,P: TX-B global transaction (shared cluster)
    O->>I: Commit or ReleaseReservation(txId)
    O->>P: approveCharge or declineCharge(txId)
    O->>O: Order CONFIRMED or CANCELLED, outbox OrderConfirmed
    O->>O: commit TX-B
    O-->>C: order result
```

## Data ownership

| Service | ScalarDB namespace | Main tables (design-scalardb decides keys) | Legacy table |
|---------|--------------------|---------------------------------------------|--------------|
| order-service | `ordering` | orders, order_lines, outbox | `orders`, `order_items` |
| inventory-service | `inventory` | stock_records, reservations, processed_events | `inventory` |
| payment-service | `payment` | payments | `payments` |
| catalog-service | `catalog` | products, outbox | `products` |
| customer-service | `customer` | customers | `users` (profile part) |
| identity provider | — (own store) | accounts, roles | `users` (credentials, role) |
| loyalty-service (conditional) | `loyalty` | points_accounts, points_entries, processed_events | — |

Cross-service references are by id only, no foreign keys across namespaces — TBD (OQ-012),
recommended option. Whether production data must be migrated: TBD (OQ-011).

## Deployment view

```mermaid
flowchart LR
    subgraph K8s["Kubernetes cluster"]
        GW["API gateway"]
        ORD["order-service"]
        INV["inventory-service"]
        PAY["payment-service + reconciler"]
        CAT["catalog-service"]
        CUS["customer-service"]
        REL["outbox relay"]
        SDBC["ScalarDB Cluster (one instance, shared)"]
    end
    DB[("Backing RDBMS (MySQL today; design-scalardb decides)")]
    IDP["Identity provider"]
    BRK[["Message broker"]]
    GW --> ORD
    GW --> CAT
    GW --> INV
    GW --> CUS
    ORD --> SDBC
    INV --> SDBC
    PAY --> SDBC
    CAT --> SDBC
    CUS --> SDBC
    REL --> SDBC
    REL --> BRK
    SDBC --> DB
    GW --> IDP
```

One ScalarDB Cluster instance (shared-cluster pattern) — no Transaction Coordinator node, no
saga server. Moving to separated clusters later is a configuration change only (ADR-012
alternatives). Infrastructure products (gateway, broker, identity provider) are chosen by
design-infrastructure.

## Domain events — consumer side

Completed in `domain-event-catalog.json` / `.md` (this phase). Published: `OrderPlaced`
(Notification), `OrderConfirmed` (Notification, Loyalty, Fulfilment-candidate). All Inventory and
Payment events stay `internal` because they are synchronous replies inside the checkout global
transactions (ADR-013). `OrderCancelled` stays `internal`: release and refund are done inside T3 /
T5, not by a subscriber. `ProductRegistered` (R-05) remains an orphan until OQ-021 models Product;
its intended consumer is Inventory via the outbox.

## Risks

| Risk | Mitigation |
|------|-----------|
| ScalarDB Cluster not licensed (OQ-026) | Saga fallback documented; decide before transformation step 6 |
| OCC contention on hot products in TX-A / TX-B | StockRecord partitioned per product (design-scalardb); retry the whole global transaction with backoff |
| Branch not ended or committed early | Follow the branch rules (every branch ends exactly once; commit only after all ended SUCCESS) — design-implementation |
| Provider timeout leaves Payment `PENDING` | Reconciler (T4); reservation hold time (OQ-023) |
| Duplicate events | Idempotent consumers keyed `orderId + eventType` |
| Consistency classes in aggregate documents say "local" | review-consistency finding; design-aggregate re-run after OQ-002 / OQ-018 … OQ-020 (ADR-012 Consequences) |

## Open questions

| ID | Question | Status | Affects |
|----|----------|--------|---------|
| OQ-025 | Approve ADR-011 … ADR-013 | unasked | Service split, integration style |
| OQ-026 | ScalarDB edition / version (Cluster 3.19+?) | unasked | ADR-012, deployment view |
| OQ-002 | Atomic or compensated checkout | unasked | ADR-012 |
| OQ-003 | Notification / Loyalty in scope | unasked | Conditional services |
| OQ-006 | Shipping in scope | unasked | Fulfilment, T8 |
| OQ-013 | Persist failed payments and cancelled orders | unasked | T3 |
| OQ-017 | Cancellation after confirmation | unasked | T5 |
| OQ-018 … OQ-020 | Consistency class of Order / StockRecord / Payment commands | unasked | ADR-012 |
| OQ-021 | Product as an aggregate | unasked | `ProductRegistered`, R-05 |
| OQ-023 | Reservation expiry | unasked | T4 |
