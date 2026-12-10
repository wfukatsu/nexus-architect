---
title: "Bounded Contexts Redesign — ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: redesign
generated_at: "2026-11-16T00:45:00Z"
input_files:
  - reports/02_evaluation/unified-improvement-plan.md
  - reports/02_evaluation/integrated-evaluation.md
  - reports/02_evaluation/ddd-strategic-evaluation.md
  - reports/03_design/domain-analysis.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/domain-code-mapping.md
  - reports/01_analysis/actors-roles-permissions.md
  - reports/before/ec-monolith/issues-and-debt.md
  - work/context.md
---

# Bounded Contexts Redesign — ec-monolith

## ELI5 — the short version

Think of it as redrawing the floor plan of a shop where one clerk does everything (an analogy).
We give each job its own desk: checkout, stock, the product list, card payments and accounts. Each
desk keeps its own ledger and the desks talk through fixed forms instead of writing in each
other's books. Points, e-mails and shipping get their own desks only if you say they are real
features.

**What it means for you**
- Checkout stays the heart of the shop and keeps its rules in one place; it asks the stock and
  payment desks for help instead of doing their work.
- Card payments are recorded by the payment desk, including declined ones once you agree.
- The product list and stock can be moved out first, with little risk.
- No desk shares a ledger with another, so each can later run as its own service.

**What you are asked to decide**
- OQ-015: approve or change the boundary and relationship decisions ADR-001, ADR-003 and ADR-006 to ADR-010.
- OQ-004: call the buyer "Customer" and the login "Account", or keep "User".
- OQ-003: whether points and notifications become real features.
- OQ-006: whether shipping is in scope and who does it.
- OQ-009: confirm checkout as the part of the shop that makes it special.

## Scope, id scheme and inputs

- **Id scheme.** This is the legacy path; no product run minted `CTX-` ids and
  `domain-analysis.md` names contexts without ids. This document mints **`BC-1` … `BC-8`** and
  uses them throughout; a later product run that mints `CTX-` should map onto them.
- **Inputs.** The handoff list of `unified-improvement-plan.md` § "Handoff to redesign"
  (Ordering, Inventory, Catalog, Payment, Identity, conditional Loyalty and Notification), the
  classification and relationships of `domain-analysis.md` §1–§4 (R-01 … R-10), the business
  rules BR-01 … BR-19 and vocabulary S-01 … S-08 of `ubiquitous-language.md`, and the debt items
  DEBT-01 … DEBT-12.
- **No learned rules** apply to this phase (`learned_rules.py list scope=redesign` returned none).
- **Decisions.** Each boundary that differs from the current code and each relationship pattern
  where another was viable is an ADR under `reports/03_design/adr/` (ADR-001 … ADR-010). All are
  `proposed`: this was a non-interactive run, so no one approved them; OQ-015 (architect review)
  or the domain question named in each record promotes them.
- **Not decided here.** The cross-context transaction mechanism for checkout (OQ-002, plan item
  S3) belongs to `design-microservices` / `design-scalardb`; aggregate boundaries belong to
  `design-aggregate`.

## Context overview

| BC | Name | Classification | Boundary type | Status | Current code | Change vs. code | ADR |
|----|------|----------------|---------------|--------|--------------|-----------------|-----|
| BC-1 | Ordering | Core — TBD (OQ-009) | Process | Target | `order` package (God service `OrderService`) | Sheds stock, payment-record, points and notification work; keeps place order, lifecycle, history | ADR-001, ADR-004, ADR-006 |
| BC-2 | Inventory | Supporting | Master with commands | Target | `inventory` package | Becomes sole writer of stock; reached only through its published commands | ADR-006, ADR-008 |
| BC-3 | Catalog | Supporting | Master | Target | `catalog` package | Read by others through a published query, not the repository | ADR-007 |
| BC-4 | Payment | Supporting (policy) + Generic (gateway) | Integration | Target | `payment` package, record written by `OrderService` | Owns its record and the provider adapter | ADR-001, ADR-009 |
| BC-5 | Identity & Customer — naming TBD (OQ-004) | Generic (identity) | Master + Supporting | Target | `user` package | `User` splits into Account (login) and Customer (buyer); others hold only the id | ADR-002, ADR-003 |
| BC-6 | Notification | Generic — conditional TBD (OQ-003) | Supporting / Integration | Conditional | log stubs in `OrderService` | Extracted, fed by Ordering events | ADR-004 |
| BC-7 | Loyalty | Supporting — conditional TBD (OQ-003) | Supporting | Conditional | log stub in `OrderService` | Extracted, fed by Ordering events | ADR-004 |
| BC-8 | Fulfilment | Supporting — conditional TBD (OQ-006) | Process | Deferred | `OrderStatus.SHIPPED` / `DELIVERED` only | Working assumption: folded into BC-1 until OQ-006 | ADR-005 |

`config` (security, seed data, constants) is infrastructure, not a context.

## Bounded Context Canvases

### BC-1 Ordering

| Part | Content |
|------|---------|
| **Name** | BC-1 Ordering |
| **Purpose** | Turns a buyer's cart into a confirmed order and keeps that order's lifecycle and history. It owns the order, its lines (with the price snapshot) and the order total, and it orchestrates the place-order pipeline: ask Catalog for prices, ask Inventory to reserve, ask Payment to charge, then confirm and commit the reservation. It is **not** responsible for stock arithmetic, the payment record, points, message delivery or account management — today `OrderService` does all of those (DEBT-01, DEBT-04). |
| **Strategic classification** | Core — assumed, TBD (OQ-009); business model role: revenue (conversion and reliability of checkout); evolution: custom-built |
| **Domain roles** | Execution (place order pipeline), specification (order lifecycle rules) |
| **Inbound communication** | Buyer via REST: command `PlaceOrder`, queries `GetMyOrders`, `GetOrder` (acting buyer taken from the authenticated principal, SEC-06). Administrator via REST: order queries and lifecycle commands (ship / deliver TBD (OQ-006)). Fulfilment events back, if BC-8 becomes separate (ADR-005) |
| **Outbound communication** | Catalog: query `GetProductsForCheckout` (OHS/PL, ADR-007). Inventory: commands `ReserveStock`, `CommitReservation`, `ReleaseReservation` (Customer-Supplier via OHS, ADR-006). Payment: commands `ChargePayment` (idempotent), `RefundPayment` (Customer-Supplier via OHS, ADR-001). Identity: customer id from principal (Conformist, ADR-003). Events published: `OrderPlaced`, `OrderConfirmed`, `OrderCancelled` (Published Language, ADR-004) |
| **Ubiquitous language** | Place order (the whole checkout, S-05); order; order line (persisted) vs cart line (input, S-02); unit price (snapshot, immutable); total amount; order status PENDING / CONFIRMED / CANCELLED (/ SHIPPED / DELIVERED TBD (OQ-006)); confirmed (order paid — not stock deduction, S-04); buyer — term TBD (OQ-004) |
| **Business decisions** | BR-06 price snapshot at order time; BR-07 total = Σ unit price × quantity (aggregate invariant, not service code); BR-08 PENDING → CONFIRMED on charge success, CANCELLED on decline; BR-09 reserve before charge, commit after charge; BR-18 guarded lifecycle transitions; BR-19 quantity > 0; BR-14 buyer sees only own orders; must reject inactive products (BR-03 gap); persist cancelled orders TBD (OQ-013) |
| **Assumptions and open questions** | Core status rests on inference (OQ-009). Consistency of reserve / charge / commit once stores split: TBD (OQ-002) — decided by design-microservices / design-scalardb. Lifecycle beyond CONFIRMED: TBD (OQ-006). Buyer naming: TBD (OQ-004). Currency of totals: TBD (OQ-007) |

### BC-2 Inventory

| Part | Content |
|------|---------|
| **Name** | BC-2 Inventory |
| **Purpose** | Keeps the stock position of each product and is the only writer of on-hand and reserved quantities. Offers reserve, commit-reservation and release commands, and stock maintenance for administrators. It is **not** responsible for what a product is or costs (Catalog) or for deciding when an order is paid (Ordering). |
| **Strategic classification** | Supporting (promoted to Core if the availability promise is the differentiator, OQ-009); business model role: revenue enabler (no overselling); evolution: custom |
| **Domain roles** | Execution (reservation), specification (availability rule) |
| **Inbound communication** | Ordering: commands `ReserveStock`, `CommitReservation`, `ReleaseReservation`; query `GetAvailability` (Customer-Supplier, Inventory is supplier, via OHS, ADR-006). Administrator: command `SetOnHandQuantity` (who may: TBD (OQ-005)). Catalog: event `ProductRegistered` (Conformist, ADR-008) |
| **Outbound communication** | Events `StockReserved`, `ReservationCommitted`, `ReservationReleased`, `ReservationRejected` (Published Language; consumers decided by design-microservices) |
| **Ubiquitous language** | Stock record (one per product); on-hand quantity (S-03); reserved quantity; available stock = on-hand − reserved; reservation; commit reservation (replaces "confirm", S-04); release; insufficient stock |
| **Business decisions** | BR-04 reserve only if available ≥ requested; BR-05 available = on-hand − reserved; BR-17 on-hand never negative; reservation concurrency-safe (DEBT-03); single check location (DEBT-12) |
| **Assumptions and open questions** | Reservation holds per order line; reservation expiry is not in the current code and is left to design-aggregate. Atomicity with order and payment: TBD (OQ-002). Stock maintenance permission: TBD (OQ-005) |

### BC-3 Catalog

| Part | Content |
|------|---------|
| **Name** | BC-3 Catalog |
| **Purpose** | Defines what is sold and at what current price: product registration, update, deactivation, listing and keyword search. It is **not** responsible for stock (Inventory) or for the price a buyer paid (Ordering keeps the snapshot). |
| **Strategic classification** | Supporting (Core only if curated merchandising is the strategy, OQ-009); business model role: revenue enabler; evolution: product-like (CRUD plus search) |
| **Domain roles** | Specification (product master), analysis-free query provider |
| **Inbound communication** | Visitors / buyers: queries `ListProducts`, `SearchProducts`, `GetProduct` (anonymous access TBD (OQ-008)). Administrator: commands `RegisterProduct`, `UpdateProduct`, `DeactivateProduct` (admin-only TBD (OQ-005)). Ordering: query `GetProductsForCheckout` (OHS/PL, ADR-007) |
| **Outbound communication** | Events `ProductRegistered`, `ProductDeactivated`, `PriceChanged` (Published Language); Inventory conforms to the product id (ADR-008) |
| **Ubiquitous language** | Product; current price (mutable — distinct from Ordering's unit price); category (free text); active product (offered for sale, S-08); product search; product registration |
| **Business decisions** | BR-03 only active products are listed, searched and sold; BR-16 registration admin-only (intended, TBD (OQ-005)); search must be parameterized (SEC-01) |
| **Assumptions and open questions** | Category stays free text (no category entity in code). Currency of prices: TBD (OQ-007) |

### BC-4 Payment

| Part | Content |
|------|---------|
| **Name** | BC-4 Payment |
| **Purpose** | Takes money for an order and keeps the record of every attempt: charge through the payment service provider, payment status, refund. It owns the `payments` record, which `OrderService` writes today (MD-02). It is **not** responsible for the order's status (Ordering reacts to the charge result). |
| **Strategic classification** | Supporting (payment record and refund policy) + Generic (card charging, bought from a provider); business model role: revenue collection, compliance (card data); evolution: product / commodity |
| **Domain roles** | Gateway (to the provider), execution (charge, refund) |
| **Inbound communication** | Ordering: commands `ChargePayment` (idempotency key = order id), `RefundPayment`; query `GetPaymentForOrder` (Customer-Supplier, Payment is supplier, via OHS, ADR-001) |
| **Outbound communication** | Payment service provider: provider API through an anti-corruption layer (ADR-009). Events `PaymentCharged`, `PaymentFailed`, `PaymentRefunded` (Published Language) |
| **Ubiquitous language** | Payment (record of an attempt); charge; amount charged (S-07); payment status PENDING / SUCCESS / FAILED / REFUNDED; card last four (`cardLastFour`, S-06); payment gateway (provider adapter); refund; payer |
| **Business decisions** | BR-10 keep last four digits only, never log card data (SEC-05); record failed attempts TBD (OQ-013); charge is idempotent per order; BR-11 (`4242` rule) is a test double of the adapter, not a business rule |
| **Assumptions and open questions** | Provider choice and its API are external. Credentials move out of code (SEC-03, OQ-001). Compensation (refund) vs. atomic charge: TBD (OQ-002) |

### BC-5 Identity & Customer

| Part | Content |
|------|---------|
| **Name** | BC-5 Identity & Customer — naming TBD (OQ-004); working names: Account (login identity) and Customer (buyer profile) |
| **Purpose** | Registers accounts, authenticates them and assigns roles; keeps the buyer's profile (name, contact e-mail). Other contexts receive only the customer id from the authenticated principal. It is **not** responsible for orders or for what a buyer bought (`Order.user` association is removed, MD-04). |
| **Strategic classification** | Generic (authentication and roles — adopt a standard identity provider / Spring Security); business model role: compliance, engagement; evolution: commodity |
| **Domain roles** | Gateway (identity), specification (roles) |
| **Inbound communication** | Visitors: command `Register`; all actors: authentication. Administrator: account queries and role management (ROLE_ADMIN enforced, SEC-02). Ordering and other contexts: customer id via the security principal (Conformist, ADR-003) |
| **Outbound communication** | Event `CustomerRegistered` (Published Language; Loyalty / Notification may consume, conditional OQ-003) |
| **Ubiquitous language** | Account (login identity, e-mail as login id); customer — or user, TBD (OQ-004); administrator; role CUSTOMER / ADMIN; registration; password hash (salted) |
| **Business decisions** | BR-01 e-mail unique per account; BR-02 new accounts get role CUSTOMER; BR-15 admin functions require ROLE_ADMIN; passwords hashed with a salted algorithm (SEC-04); entities never leave the API (SEC-07) |
| **Assumptions and open questions** | Naming and the Account / Customer split: TBD (OQ-004), ADR-002. Whether the customer profile later becomes its own context (e.g. addresses for shipping, OQ-006) is left open |

### BC-6 Notification (conditional)

| Part | Content |
|------|---------|
| **Name** | BC-6 Notification — exists only if OQ-003 answers "in scope" |
| **Purpose** | Delivers messages triggered by business events: order confirmation to the buyer, new-order notice to the administrator. It is **not** responsible for deciding when an order is confirmed. |
| **Strategic classification** | Generic; business model role: engagement; evolution: commodity (mail service) |
| **Domain roles** | Gateway (to the mail server) |
| **Inbound communication** | Ordering events `OrderPlaced`, `OrderConfirmed` (Published Language, ADR-004) |
| **Outbound communication** | Mail server via an anti-corruption layer (R-10) |
| **Ubiquitous language** | Order confirmation e-mail; admin notification; message; recipient |
| **Business decisions** | BR-13 notify buyer on order, admin on each new order; delivery failure never fails an order |
| **Assumptions and open questions** | Scope: TBD (OQ-003). SMTP credentials out of code (OQ-001) |

### BC-7 Loyalty (conditional)

| Part | Content |
|------|---------|
| **Name** | BC-7 Loyalty — exists only if OQ-003 answers "in scope" |
| **Purpose** | Awards and keeps the points a customer earns on confirmed orders. It is **not** responsible for order totals (it receives them). |
| **Strategic classification** | Supporting (Core only if retention is the strategy, OQ-009); business model role: engagement / retention; evolution: custom (a single formula today) |
| **Domain roles** | Execution (award points), analysis (balance) |
| **Inbound communication** | Ordering event `OrderConfirmed` with customer id and total amount (Published Language, ADR-004) |
| **Outbound communication** | Event `PointsAwarded` (Published Language) |
| **Ubiquitous language** | Loyalty points; points ledger; award; balance |
| **Business decisions** | BR-12 points = ⌊total ÷ 100⌋ per confirmed order (unit TBD (OQ-007)); one award per order (idempotent on order id) |
| **Assumptions and open questions** | Scope: TBD (OQ-003). Reversal of points on refund is not in the current code; left open |

### BC-8 Fulfilment (deferred)

| Part | Content |
|------|---------|
| **Name** | BC-8 Fulfilment — working assumption: not a separate context; its transitions stay in BC-1 until OQ-006 (ADR-005) |
| **Purpose** | Would ship and deliver confirmed orders and report progress back to Ordering. It is **not** responsible for payment or stock. |
| **Strategic classification** | Supporting — conditional, TBD (OQ-006); business model role: revenue delivery; evolution: product (carrier integration) |
| **Domain roles** | Execution (shipment) |
| **Inbound communication** | If separate: Ordering event `OrderConfirmed` (Customer-Supplier + Published Language, R-08) |
| **Outbound communication** | If separate: events `OrderShipped`, `OrderDelivered` back to Ordering |
| **Ubiquitous language** | Shipment; shipped; delivered; shipping address (not modelled today) |
| **Business decisions** | BR-18 SHIPPED only after CONFIRMED, DELIVERED only after SHIPPED |
| **Assumptions and open questions** | Scope and actor: TBD (OQ-006) |

## Aggregate list (interior — decided by design-aggregate)

Listed here as candidates from the code and the canvases; `design-aggregate` decides the
boundaries, invariants and ids (`AGG-`). No ADR is written for them here.

| BC | Candidate aggregate | Entities / value objects (candidate) | Invariants it would hold | From code |
|----|---------------------|--------------------------------------|--------------------------|-----------|
| BC-1 | Order | Order (root), OrderLine; Money, Quantity, OrderStatus, CustomerId, ProductId | BR-06, BR-07, BR-08, BR-18, BR-19 | `Order`, `OrderItem` |
| BC-2 | StockItem (stock record) | StockItem (root), Reservation; Quantity, ProductId, OrderId | BR-04, BR-05, BR-17 | `Inventory` |
| BC-3 | Product | Product (root); Money (current price), Category | BR-03, BR-16 | `Product` |
| BC-4 | Payment | Payment (root); Money, CardLastFour, PaymentStatus, OrderId | BR-10, idempotent charge | `Payment` |
| BC-5 | Account | Account (root); Email, PasswordHash, Role | BR-01, BR-02, BR-15 | `User` |
| BC-5 | Customer — naming TBD (OQ-004) | Customer (root); name, contact e-mail | — | `User` (profile fields) |
| BC-6 | Notification (conditional) | Message; Recipient | BR-13 | none |
| BC-7 | PointsAccount (conditional) | PointsAccount (root), PointsEntry | BR-12 | none |
| BC-8 | Shipment (deferred) | Shipment | BR-18 (ship / deliver part) | none |

Cross-context references are by id only (`CustomerId`, `ProductId`, `OrderId`), with no database
foreign keys across contexts — TBD (OQ-012), recommended option.

## Incremental migration path

Follows the improvement plan roadmap; each step keeps the monolith running.

| Step | What moves | Plan items | Gate |
|------|-----------|------------|------|
| 0 | Quick wins inside the monolith: secrets, SQL injection, DTOs, `Money` / `Quantity`, characterization tests, safe reservation | Q1–Q7 | OQ-001 |
| 1 | Inside the monolith, enforce the boundaries: `Order.user` → customer id; Ordering calls Inventory / Payment / Catalog through interfaces (the future OHS contracts); Payment writes its own record | S1, S2, S5 | ADR-001, ADR-003, ADR-006, ADR-007 |
| 2 | Publish domain events; move points and notification to handlers | S4 | OQ-003, ADR-004 |
| 3 | Guarded lifecycle | S6 | OQ-006, ADR-005 |
| 4 | Extract Catalog, then Inventory, each with its own schema | S7 | ADR-007, ADR-008 |
| 5 | Choose the checkout transaction mechanism, then extract Payment and Ordering; Identity behind a standard identity provider | S3, S8 | OQ-002 (design-microservices / design-scalardb) |

## Open questions

| ID | Question | Status | Affects |
|----|----------|--------|---------|
| OQ-015 | Do you approve the redesign's boundary and relationship decisions ADR-001 … ADR-010 as proposed? | unasked | All ADRs not gated on a domain question |
| OQ-002 | Atomic or compensated checkout once split | unasked | BC-1, BC-2, BC-4 integration style |
| OQ-003 | Loyalty points and notifications in scope | unasked | BC-6, BC-7, ADR-004 |
| OQ-004 | "Customer" / "Account" vs "User" | unasked | BC-5, ADR-002 |
| OQ-005 | Product registration admin-only | unasked | BC-3, BC-2 permissions |
| OQ-006 | Shipping and delivery in scope, and by whom | unasked | BC-8, BC-1 lifecycle, ADR-005 |
| OQ-007 | Currency | unasked | Money, BR-12, ADR-010 |
| OQ-009 | Core domain | unasked | Classification of BC-1, BC-2, BC-3, BC-7 |
| OQ-012 | ID-only cross-context references | unasked | All references |
| OQ-013 | Persist failed payments and cancelled orders | unasked | BC-1, BC-4 |
