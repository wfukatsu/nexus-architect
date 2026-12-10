---
title: "Domain-Code Mapping — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze
generated_at: "2026-11-15T21:56:17Z"
input_files:
  - reports/01_analysis/ubiquitous-language.md
  - reports/01_analysis/actors-roles-permissions.md
  - reports/before/ec-monolith/codebase-structure.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/ddd-readiness.md
  - src/main/java/com/example/ec
---

# Domain-Code Mapping — ec-monolith

## ELI5 — the short version

Think of it as matching the shop's rule book to the people who actually carry out each rule (an
analogy). The package names already match the shop's departments, which is good. But almost every
rule about orders, stock and payment is carried out by one class, the stock rule is checked twice,
and several rules the business obviously needs — "stock never goes below zero", "only certain
status changes are allowed" — are written nowhere.

**What it means for you**
- The code is already split by department, so the redesign starts from a sensible shape.
- One class makes every checkout decision, so changing checkout is risky until tests exist.
- Some rules exist only as hopes: stock can oversell under load, and order statuses can jump anywhere.
- Some business words have no code at all: shipping, refunds, currency, a points balance.

**What you are asked to decide**
- OQ-002: whether order, stock and payment must succeed or fail together once they are split.
- OQ-003: whether points and notifications become real features.
- OQ-004: whether the buyer is called "Customer" or "User".
- OQ-005: whether only administrators may add products and maintain stock.
- OQ-006 and OQ-007: whether shipping is in scope, and which currency amounts use.

## Concept → code

| Domain concept (term) | Area | Entity / value | Behaviour (service) | Persistence | API | Fit |
|-----------------------|------|----------------|---------------------|-------------|-----|-----|
| Customer / User account (T-01, T-02) | Identity | `user.User` | `UserService.register`, `findById`, `findByEmail`, `loadUserByUsername` | `UserRepository` → `users` | `POST /api/auth/register`, `GET /api/users/{id}` | Partial — named User (S-01, OQ-004) |
| Role (T-04) | Identity | `User.Role` enum | `loadUserByUsername` builds authority | column `users.role` | — | Partial — never evaluated |
| Product (T-08) | Catalog | `catalog.Product` | `ProductService.getAllProducts`, `getProduct`, `createProduct`, `searchProducts`, `getByCategory` | `ProductRepository` → `products` | `/api/products`, `/{id}`, `/search`, `POST` | Good |
| Price (T-09) | Catalog | `Product.price` (`BigDecimal`) | none | column | — | Partial — no Money / currency (OQ-007) |
| Category (T-10) | Catalog | `Product.category` (`String`) | `findByCategory`, `findActiveByCategory` (unused) | column | via search | Weak — free text |
| Active product (T-11) | Catalog | `Product.active` | `findByActiveTrue`, `searchProducts` | column | — | Partial — no deactivate operation; `getProduct` ignores it |
| Inventory (T-15–T-18) | Inventory | `inventory.Inventory` with `getAvailable()` | `InventoryService.reserve`, `confirm`, `release`, `setStock` | `InventoryRepository` → `inventory` | none | Partial — logic in service, entity anemic |
| Reservation (T-19) | Inventory | `Inventory.reserved` | `InventoryService.reserve` | column | — | Good name; race-prone (DEBT-03) |
| Stock confirmation (T-20) | Inventory | `Inventory.quantity`, `reserved` | `InventoryService.confirm` | columns | — | Partial — homonym with order CONFIRMED (S-04) |
| Reservation release (T-21) | Inventory | — | `InventoryService.release` | — | — | Dead code |
| Order (T-23) | Ordering | `order.Order` | `OrderService.placeOrder`, `getOrderById`, `getOrdersByUser` | `OrderRepository` → `orders` | `/api/orders` | Partial — God service (DEBT-01) |
| Order item (T-24) | Ordering | `order.OrderItem` | built inside `placeOrder` | `order_items` (cascade from `Order`) | embedded in Order JSON | Good |
| Unit price snapshot (T-25) | Ordering | `OrderItem.unitPrice`, `productName` | `placeOrder` step 2 | columns | — | Good |
| Total amount (T-26) | Ordering | `Order.totalAmount` | computed in `placeOrder` | column | — | Partial — not derived from items by the entity |
| Order status (T-29–T-32) | Ordering | `Order.OrderStatus` | `placeOrder` sets PENDING → CONFIRMED / CANCELLED | column (string) | — | Partial — no transition guard (DEBT-08) |
| Cart (T-28) | Ordering | none (`List<Map<String,Object>>`) | parsed three times in `placeOrder` | none | request body `items` | Gap — no type |
| Payment (T-34) | Payment | `payment.Payment` | saved by `OrderService.placeOrder` step 6 | `PaymentRepository` → `payments` | none | Partial — owned by OrderService |
| Charge (T-35) | Payment | — | `PaymentGateway.charge` | — | — | Partial — mock; called from order |
| Payment status (T-36) | Payment | `Payment.PaymentStatus` | only SUCCESS written | column | — | Partial — FAILED, REFUNDED unused |
| Loyalty points (T-40) | Loyalty | none | `placeOrder` step 8 (log) | none | — | Gap (OQ-003) |
| Confirmation e-mail, admin notification (T-41, T-42) | Notification | none | `sendOrderConfirmationEmail`, `notifyAdmin` (log) | none | — | Gap (OQ-003) |
| Shipment, delivery | Ordering / Fulfilment | `OrderStatus.SHIPPED`, `DELIVERED` | none | none | none | Gap (OQ-006) |
| Refund (T-39) | Payment | `PaymentStatus.REFUNDED` | none | none | none | Gap |
| Currency, Money | shared | none | none | none | — | Gap (OQ-007) |

## Code → concept (package view)

```mermaid
flowchart TB
    subgraph order_pkg["order"]
        OS["OrderService (checkout, points, email, admin notice)"]
        O["Order / OrderItem"]
    end
    subgraph inventory_pkg["inventory"]
        IS["InventoryService"]
        I["Inventory"]
    end
    subgraph payment_pkg["payment"]
        PG["PaymentGateway"]
        P["Payment"]
    end
    subgraph catalog_pkg["catalog"]
        PR["Product"]
    end
    subgraph user_pkg["user"]
        U["User"]
    end
    OS -->|"repository + service"| IS
    OS -->|"repository (direct read)"| I
    OS -->|"gateway + repository"| PG
    OS -->|"repository (direct write)"| P
    OS -->|"repository (price read)"| PR
    OS -->|"repository"| U
    O -->|"JPA @ManyToOne"| U
    O -.->|"productId (by id)"| PR
    P -.->|"orderId (by id)"| O
    I -.->|"productId (by id)"| PR
```

Every cross-area arrow starts in `order` (DEBT-04). References between order, payment, inventory
and product are by id, except `Order.user`, which is a JPA object association.

## Business rules and where they live

| ID | Rule | Location | Enforced? | Note |
|----|------|----------|-----------|------|
| BR-01 | E-mail must be unique per account | `UserService.register` (`existsByEmail`), `User.email` unique column | Yes (service + DB) | Check-then-insert race; DB constraint backs it |
| BR-02 | New accounts get role CUSTOMER | `UserService.java:31` | Yes | |
| BR-03 | Only active products are listed and searched | `ProductService.getAllProducts`, `searchProducts` | Partly | `getProduct` and checkout accept inactive products |
| BR-04 | An order may only be placed if available stock ≥ requested quantity, per item | `OrderService.java:84-88` **and** `InventoryService.java:23-26` | Yes, twice (DEBT-12) | Not atomic under concurrency (DEBT-03) |
| BR-05 | Available = on-hand − reserved | `Inventory.getAvailable()` | Yes | The only behaviour on any entity |
| BR-06 | Order line captures product name and price at order time | `OrderService.java:93-98` | Yes | |
| BR-07 | Order total = Σ unit price × quantity | `OrderService.java:100` | Yes, in service | Not an entity invariant |
| BR-08 | New order starts PENDING; CONFIRMED after successful payment; CANCELLED on decline | `OrderService.java:114, 144, 159` | Partly | CANCELLED is rolled back with the exception (DEBT-02) |
| BR-09 | Reserve before charge; confirm (deduct) stock after successful charge | `OrderService.placeOrder` steps 3, 7 | Yes, in one local transaction | Atomicity depends on one DB (DEBT-02, OQ-002) |
| BR-10 | Payment record only for successful charges, storing last four digits | `OrderService.java:150-156` | Yes | Failed attempts leave no record |
| BR-11 | Card approved only when number starts with 4242 (mock) | `PaymentGateway.java:26` | Yes | Test-double behaviour, not a business rule |
| BR-12 | Loyalty points = ⌊total ÷ 100⌋ per order | `OrderService.java:170` | No — logged only | `intValue()` truncates; unit depends on currency (OQ-003, OQ-007) |
| BR-13 | Customer is notified on order; admin notified of each new order | `OrderService.java:175-178` | No — logged only | OQ-003 |
| BR-14 | Customers see only their own orders and profile | intended (comments) | **No** | SEC-06 |
| BR-15 | Admin functions require ROLE_ADMIN | intended (comment `UserController.java:40`) | **No** | SEC-02 |
| BR-16 | Product registration is admin-only | intended (label `ProductController.java:43`) | **No** | OQ-005 |
| BR-17 | Stock never becomes negative | implied | **No** | `confirm` subtracts unchecked; no DB check constraint |
| BR-18 | Order status transitions follow PENDING → CONFIRMED → SHIPPED → DELIVERED, CANCELLED from PENDING | implied by enum order | **No** | No guard (DEBT-08); SHIPPED/DELIVERED unused (OQ-006) |
| BR-19 | Order quantity must be positive | implied | **No** | Negative quantity would increase available stock via `reserve` |

## Gaps

### Domain concepts not reflected in code

| Concept | Impact |
|---------|--------|
| Shipment / fulfilment | Order lifecycle stops at CONFIRMED (OQ-006) |
| Refund, failed payment record | No compensation path once payment is separated (OQ-002) |
| Money with currency | Amounts are bare `BigDecimal` (OQ-007) |
| Cart / cart line | Untyped `Map` input (DEBT-07) |
| Points ledger, notifications | Stubs (OQ-003) |
| Status transition invariants, non-negative stock, positive quantity | BR-17–BR-19 unenforced |

### Code not reflecting a domain concept (technical or dead)

| Code | Status |
|------|--------|
| `InventoryService.release`, `setStock` | No caller |
| `ProductService.getByCategory`, `ProductRepository.findActiveByCategory`, `OrderRepository.findByUserEmail` | No caller |
| `AppConstants.BACKUP_DB_*`, `PAYMENT_SECRET`, `SMTP_PASSWORD` | Unused; secrets (SEC-03) |
| `UserController.adminListUsers` | Returns a fixed string |

### Misplaced responsibilities

| Responsibility | Lives in | Belongs to (candidate) |
|----------------|----------|------------------------|
| Stock availability check | `OrderService` | Inventory |
| Payment record creation | `OrderService` | Payment |
| Points calculation | `OrderService` | Loyalty (if in scope, OQ-003) |
| E-mail and admin notice | `OrderService` | Notification (if in scope, OQ-003) |
| Price lookup | `OrderService` via `ProductRepository` | Catalog (query) |
| Transaction boundary across order, inventory, payment | `@Transactional placeOrder` | Explicit cross-context coordination (OQ-002) |

## Candidate bounded contexts (confirmed by this mapping)

| Context | Package | Core concepts | Classification hint |
|---------|---------|---------------|---------------------|
| Ordering | `order` | Order, OrderItem, OrderStatus, checkout | Core |
| Inventory | `inventory` | Inventory, reservation, confirmation, release | Core / supporting |
| Catalog | `catalog` | Product, price, category, active | Supporting |
| Payment | `payment` | Payment, charge, payment status | Supporting (gateway generic) |
| Identity / Customer | `user` | User account, role, credentials | Generic |
| Loyalty, Notification | stubs | Points, e-mails | Depends on OQ-003 |

Classification is for `/architect:map-domains` to settle; this table records only what the code supports.

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-002 | Must order, stock reservation and payment be atomic once split, or is compensation acceptable? | unasked |
| OQ-003 | Are loyalty points and notifications in scope as features? | unasked |
| OQ-004 | Should the buyer be called "Customer" or "User" in the target model? | unasked |
| OQ-005 | Is registering a product restricted to administrators? | unasked |
| OQ-006 | Are shipping and delivery in scope? | unasked |
| OQ-007 | In which currency are prices, totals and points expressed? | unasked |
