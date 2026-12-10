---
title: "System Overview — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze
generated_at: "2026-11-15T21:56:17Z"
input_files:
  - reports/before/ec-monolith/codebase-structure.md
  - reports/before/ec-monolith/technology-stack.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/ddd-readiness.md
  - README.md
  - src/main/java/com/example/ec
  - src/main/resources/application.properties
---

# System Overview — ec-monolith

## ELI5 — the short version

Think of it as a small corner shop run by one very busy clerk (an analogy): the same person takes
the order, checks the shelf, rings up the card, writes the receipt and is supposed to tell the
manager. It works for a small shop, but everything depends on that one clerk, and some of the
jobs they "do" (loyalty points, emails, telling the manager) are only noted down, never actually
done.

**What it means for you**
- The shop sells products online through a programmatic interface only; there are no screens.
- Placing an order is one all-or-nothing step today; splitting the system up means deciding how
  a failed payment is undone.
- Some advertised jobs are only placeholders: points, confirmation emails, admin alerts, shipping.
- Who is allowed to do what is not enforced as intended: admin pages are open and any signed-in
  user can add products.

**What you are asked to decide**
- OQ-003: whether loyalty points and notifications are real features.
- OQ-005: whether only administrators may add products.
- OQ-006: whether shipping and delivery are part of this system, and who performs them.
- OQ-007: what currency prices and points are counted in.

## Business context

`ec-monolith` is a business-to-consumer online shop (e-commerce) back end. Customers register,
browse and search a product catalog, and place orders paid by card; the system reserves stock,
charges the card through a payment gateway, and records the payment. One administrator account is
seeded at start-up (`DataLoader.java:45-47`).

The sample catalog (`DataLoader.java:54-65`) is consumer electronics in four categories —
Electronics, Peripherals, Accessories, Wearables — with 50 units of stock each. Prices such as
`89800` and `128000` suggest Japanese yen, but no currency is modelled anywhere: currency is
TBD (OQ-007).

The system is a single Spring Boot 3.2.5 / Java 17 deployable over one MySQL 8 schema, exposing a
REST API documented by springdoc (Swagger UI). There is no presentation layer; clients are API
callers (`technology-stack.md`, `codebase-structure.md`).

## Key features

| # | Feature | Entry point | Implementation | State |
|---|---------|-------------|----------------|-------|
| F-01 | Customer registration | `POST /api/auth/register` | `UserController.register` → `UserService.register` | Working; MD5 password hash (SEC-04), password logged (SEC-05) |
| F-02 | Authentication (HTTP Basic) | every non-public request | `SecurityConfig.filterChain`, `UserService.loadUserByUsername` | Working; roles granted as `ROLE_CUSTOMER` / `ROLE_ADMIN` |
| F-03 | View a user profile | `GET /api/users/{id}` | `UserController.getUser` | Working; no ownership check (SEC-06), returns password hash (SEC-07) |
| F-04 | Browse catalog (active products) | `GET /api/products` | `ProductService.getAllProducts` → `findByActiveTrue` | Working |
| F-05 | View product | `GET /api/products/{id}` | `ProductService.getProduct` | Working; returns inactive products too |
| F-06 | Search products by keyword | `GET /api/products/search` | `ProductService.searchProducts` (native SQL) | Working; SQL injection (SEC-01) |
| F-07 | Register a product (catalog management) | `POST /api/products` | `ProductService.createProduct` | Working; labelled "admin only" but open to any authenticated user (OQ-005) |
| F-08 | Place an order (checkout) | `POST /api/orders` | `OrderService.placeOrder` | Working; God method (DEBT-01) |
| F-09 | View an order | `GET /api/orders/{id}` | `OrderService.getOrderById` | Working; IDOR (SEC-06) |
| F-10 | Order history | `GET /api/orders?userId=` | `OrderService.getOrdersByUser` | Working; N+1 (DEBT-06), userId taken from request (SEC-06) |
| F-11 | Admin user list | `GET /api/admin/users` | `UserController.adminListUsers` | Stub string; publicly reachable (SEC-02) |
| F-12 | Loyalty points | inside checkout | `OrderService.placeOrder` step 8 | Stub — computed and logged only (OQ-003) |
| F-13 | Order confirmation email | inside checkout | `OrderService.sendOrderConfirmationEmail` | Stub — log only (OQ-003) |
| F-14 | Admin new-order notification | inside checkout | `OrderService.notifyAdmin` | Stub — log only (OQ-003) |
| F-15 | Stock maintenance | none (no endpoint) | `InventoryService.setStock`, `release` | Code only, unreachable; seeding via `DataLoader` |
| F-16 | Shipping / delivery | none | `Order.OrderStatus.SHIPPED`, `DELIVERED` | Not implemented — statuses never set (OQ-006) |
| F-17 | Refund | none | `Payment.PaymentStatus.REFUNDED` | Not implemented — status never set |

## Core business flow: checkout

```mermaid
sequenceDiagram
    autonumber
    actor C as "Customer"
    participant OC as "OrderController"
    participant OS as "OrderService"
    participant INV as "InventoryService"
    participant PG as "PaymentGateway (mock)"
    participant DB as "MySQL (one transaction)"
    C->>OC: POST /api/orders (userId, items, cardNumber)
    OC->>OS: placeOrder
    OS->>DB: load User, Inventory, Product per item
    Note over OS: check available >= quantity, snapshot unitPrice, sum totalAmount
    OS->>INV: reserve(productId, qty) per item
    OS->>DB: save Order (PENDING) + OrderItems
    OS->>PG: charge(cardNumber, total, apiKey)
    alt declined
        OS->>DB: set CANCELLED, then throw (whole transaction rolls back)
    else approved
        OS->>DB: save Payment (SUCCESS, cardLastFour)
        OS->>DB: Order CONFIRMED
        OS->>INV: confirm(productId, qty) per item
        Note over OS: points = total / 100 (log), email (log), admin notice (log)
    end
    OS-->>C: Order entity (200)
```

The whole flow is one `@Transactional` method (`OrderService.java:62-182`). On a declined card
the CANCELLED status and the reservation are both rolled back by the exception, so no trace of
the failed attempt survives (DEBT-02). The mock gateway approves only card numbers starting with
`4242` (`PaymentGateway.java:26`).

## System boundaries

```mermaid
flowchart LR
    Customer["Customer (API client)"] -->|"HTTP Basic, REST"| App
    Admin["Administrator"] -->|"REST"| App
    Anonymous["Anonymous visitor"] -->|"register, admin (open)"| App
    subgraph App["ec-monolith (Spring Boot)"]
        user["user"]
        catalog["catalog"]
        inventory["inventory"]
        order["order"]
        payment["payment"]
        config["config"]
    end
    App -->|"JPA"| MySQL[("MySQL ecdb")]
    App -.->|"charge (mocked in-process)"| PSP["Payment service provider"]
    App -.->|"SMTP (not wired; log only)"| SMTP["Mail server"]
```

| Boundary | Inside the system | Outside / not implemented |
|----------|-------------------|---------------------------|
| Users | Registration, credential check, two roles | Profile update, password reset, account deletion |
| Catalog | Create, list, view, search products; `active` flag | Update, deactivate, delete products; category management |
| Inventory | Reserve / confirm / release logic; on-hand and reserved counts | Any stock-maintenance endpoint; receiving goods |
| Orders | Create, view, list | Cancel by customer, ship, deliver, return |
| Payment | One charge per order, payment record | Real gateway integration, refunds, retries, idempotency |
| Notification, loyalty | Log statements only | Real e-mail, points ledger (OQ-003) |

External systems named in code: a payment service provider (`AppConstants.PAYMENT_API_KEY`,
mocked by `PaymentGateway`), an SMTP server (`AppConstants.SMTP_*`, never connected) and a backup
database (`AppConstants.BACKUP_DB_*`, never used).

## Domain areas found

The six Java packages map onto five business areas plus configuration; two further areas exist
only as stubs inside `OrderService`.

| Area | Package | Classes | Role in the business |
|------|---------|---------|----------------------|
| Identity / Customer | `user` | `User`, `UserService`, `UserController`, `UserRepository` | Who buys and who administers |
| Catalog | `catalog` | `Product`, `ProductService`, `ProductController`, `ProductRepository` | What is for sale and at what price |
| Inventory | `inventory` | `Inventory`, `InventoryService`, `InventoryRepository` | How many units can be sold |
| Ordering | `order` | `Order`, `OrderItem`, `OrderService`, `OrderController`, `OrderRepository` | The purchase and its lines |
| Payment | `payment` | `Payment`, `PaymentGateway`, `PaymentRepository` | Charging the customer |
| Loyalty (stub) | in `order` | `OrderService.placeOrder` step 8 | Points per purchase (OQ-003) |
| Notification (stub) | in `order` | `sendOrderConfirmationEmail`, `notifyAdmin` | Telling customer and admin (OQ-003) |
| Configuration | `config` | `SecurityConfig`, `DataLoader`, `AppConstants` | Technical; not a business area |

Details: `ubiquitous-language.md`, `actors-roles-permissions.md`, `domain-code-mapping.md`.

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-003 | Are loyalty points and notifications in scope as features? | unasked |
| OQ-005 | Is registering a product restricted to administrators? | unasked |
| OQ-006 | Are shipping and delivery in scope, and which actor moves an order to SHIPPED / DELIVERED? | unasked |
| OQ-007 | In which currency are prices, totals and points expressed? | unasked |
