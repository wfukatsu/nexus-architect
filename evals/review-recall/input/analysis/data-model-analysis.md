---
title: "Data Model Analysis — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze-data-model
generated_at: "2026-11-15T22:10:00Z"
input_files:
  - reports/01_analysis/system-overview.md
  - reports/01_analysis/ubiquitous-language.md
  - reports/before/ec-monolith/issues-and-debt.md
  - src/main/java/com/example/ec
  - src/main/resources/application.properties
  - docker-compose.yml
---

# Data Model Analysis — ec-monolith

## ELI5 — the short version

Think of the shop's data as a set of six filing cabinets (an analogy): users, products, stock, orders, order lines and payments. Today they all sit in one room with one lock, so the staff can update several cabinets in one move and never leave a half-finished job. The cabinets point at each other by number only, and most of those pointers are not checked, so a stray number can go unnoticed.

- Six tables in one MySQL database; only the order-to-user and line-to-order links are enforced by the database.
- Stock counts have no guard against going negative, so two simultaneous orders can oversell.
- Splitting the cabinets into separate stores means the "one move" guarantee disappears and must be rebuilt.
- No schema scripts exist: the tables are rebuilt from the code on each start and wiped on shutdown.

What you are asked to decide:
- OQ-011: is there real data to migrate, or do we start fresh?
- OQ-012: may links across contexts become number-only references?
- OQ-013: must failed payments be kept as records?
- OQ-002 and OQ-007 (already open): how strict the cross-store guarantee must be, and the currency.

## Scope and method

Static analysis of the JPA entities, Spring Data repositories, the services that touch them and `application.properties`. There is no DDL, migration script or live database in the repository (`spring.jpa.hibernate.ddl-auto=create-drop`, DEBT-09). **The physical schema below is therefore derived from the annotations and the Hibernate/MySQL defaults, not observed**; column types marked "derived" can differ in a real database. No database investigation run was supplied, so no statistics (row counts, index usage) exist and none are inferred.

Evidence: `src/main/java/com/example/ec/<module>/<Entity>.java`, repositories beside them, `OrderService.placeOrder`, `InventoryService`, `ProductService.searchProducts`.

## Entity inventory

| Entity | Table | Module | Key | Business meaning (ubiquitous language) | Source |
|--------|-------|--------|-----|-----------------------------------------|--------|
| User | `users` | user | `id` BIGINT identity | Buyer and administrator login identity (role CUSTOMER or ADMIN) | `user/User.java` |
| Product | `products` | catalog | `id` BIGINT identity | Sellable item with price and a free-text category | `catalog/Product.java` |
| Inventory | `inventory` | inventory | `id` BIGINT identity | Stock record per product: on-hand quantity and reserved quantity | `inventory/Inventory.java` |
| Order | `orders` | order | `id` BIGINT identity | A purchase: status, total, owner | `order/Order.java` |
| OrderItem | `order_items` | order | `id` BIGINT identity | One line of an order with a snapshot of product name and unit price | `order/OrderItem.java` |
| Payment | `payments` | payment | `id` BIGINT identity | Record of a successful charge for an order, card last four digits only | `payment/Payment.java` |

Two enumerations are stored as strings: `Order.OrderStatus` (PENDING, CONFIRMED, SHIPPED, DELIVERED, CANCELLED) and `Payment.PaymentStatus` (PENDING, SUCCESS, FAILED, REFUNDED) and `User.Role` (CUSTOMER, ADMIN). With Hibernate 6 on MySQL these are likely created as native `enum(...)` columns (derived; not verified).

Points and notifications have no tables: they are computed or logged only (DEBT-11, OQ-003).

### Attribute detail

| Table | Column (derived name) | Java type | Null? | Constraint / note |
|-------|-----------------------|-----------|-------|-------------------|
| users | id, email, password_hash, name, role, created_at | Long, String, String, String, Role, LocalDateTime | email, password_hash, name NOT NULL; role, created_at nullable | `email` UNIQUE. `password_hash` is unsalted MD5 (S3), outside this report's scope |
| products | id, name, description, price, category, active | Long, String, String(2000), BigDecimal, String, boolean | name, price NOT NULL; description, category nullable | No CHECK on `price >= 0`; category is free text |
| inventory | id, product_id, quantity, reserved | Long, Long, Integer, Integer | product_id, quantity, reserved NOT NULL | `product_id` UNIQUE, **no FK** to products; `available` = quantity - reserved is computed in code, not stored |
| orders | id, user_id, status, total_amount, created_at, updated_at | Long, User, enum, BigDecimal, LocalDateTime x2 | user_id, total_amount NOT NULL; status and timestamps nullable | FK user_id to users |
| order_items | id, order_id, product_id, product_name, quantity, unit_price | Long, Order, Long, String, Integer, BigDecimal | all NOT NULL | FK order_id to orders; `product_id` is a plain number, **no FK** |
| payments | id, order_id, amount, status, card_last_four, created_at | Long, Long, BigDecimal, enum, String, LocalDateTime | order_id, amount NOT NULL; others nullable | `order_id` is a plain number, **no FK**, not unique |

## Relationships

| From | To | Cardinality | Enforced by | Evidence |
|------|----|-------------|-------------|----------|
| orders | users | many-to-one, mandatory | Database FK | `Order.user` `@ManyToOne` `@JoinColumn(nullable=false)` |
| order_items | orders | many-to-one, mandatory; cascade ALL | Database FK | `OrderItem.order`, `Order.items` `cascade=ALL` |
| order_items | products | many-to-one | Nothing (plain `productId`) | `OrderItem.productId` |
| inventory | products | one-to-one | UNIQUE only, no FK | `Inventory.productId` unique |
| payments | orders | many-to-one (one expected) | Nothing (plain `orderId`) | `Payment.orderId`; `findByOrderId` returns a list |

Only the first two are true foreign keys. Three of five relationships exist by convention only, and `placeOrder` is the only code that keeps them consistent.

## Normalization assessment

| Finding | Form | Verdict | Reason |
|---------|------|---------|--------|
| `order_items.product_name`, `unit_price` copy product data | Denormalization | **Intentional, correct** | Price and name at purchase time must not change when the catalog changes; keep as a snapshot |
| `orders.total_amount` equals the sum of line totals | Redundant derived value | **Acceptable, unguarded** | Set once in `placeOrder`; no constraint ties it to the lines. Keep, but make it an invariant of the Order aggregate |
| `inventory.available` computed | Derived, not stored | Good | Avoids an update anomaly |
| `products.category` free-text string | 1NF holds, no category entity | **Problematic (minor)** | Typos create new categories; no category attributes possible. Whether a Category entity is needed depends on catalog needs (OQ-009 context) |
| `payments.card_last_four` | Personal data snapshot | Acceptable | Last four digits only; full card number is never stored (but is logged, S4) |
| Nullable `status`, `created_at` | Integrity gap | **Problematic** | Code always sets them; the database allows NULL |

Overall the tables are in 3NF. The weaknesses are missing constraints, not structure.

## Index analysis

Indexes below are derived (MySQL/InnoDB creates an index for each FK and unique constraint); none are declared with `@Index`.

| Access path (repository / code) | Index available | Assessment |
|---------------------------------|-----------------|------------|
| `users.email` lookup (`findByEmail`, `existsByEmail`, login) | UNIQUE | Good |
| `inventory.product_id` lookup (`findByProductId`, every order line) | UNIQUE | Good |
| `orders.user_id` (`findByUserId`, order history) | FK index | Good, but the access is N+1 (DEBT-06) |
| `order_items.order_id` (lazy `items`) | FK index | Good |
| `payments.order_id` (`findByOrderId`) | **None** | Missing; table scan grows with payments |
| `products.active`, `products.category` (`findByActiveTrue`, `findByCategory`, search) | **None** | Low-selectivity `active`; category index worthwhile; the search uses `LIKE '%x%'`, which no B-tree index serves (full scan) |
| `orders` by `user.email` (`findByUserEmail`, unused) | Join on users.email | Dead code (DEBT-11) |

Seed volume is 10 products, so none of this hurts today; the findings matter only if volumes grow. Real volumes are unknown (OQ-011).

## Integrity constraint completeness

| Constraint class | Present | Missing |
|------------------|---------|---------|
| Primary keys | All six tables | None |
| UNIQUE | `users.email`, `inventory.product_id` | `payments.order_id` (or `(order_id, status)`) if one successful payment per order is a rule; `order_items (order_id, product_id)` if duplicate lines are disallowed |
| FOREIGN KEY | `orders.user_id`, `order_items.order_id` | `order_items.product_id`, `inventory.product_id`, `payments.order_id` (see OQ-012 for whether they should exist in the target) |
| NOT NULL | Most business columns | `orders.status`, `payments.status`, `users.role`, timestamps |
| CHECK | **None** | `products.price >= 0`, `inventory.quantity >= 0`, `inventory.reserved BETWEEN 0 AND quantity`, `order_items.quantity > 0`, `payments.amount >= 0` (MySQL 8.0.16+ enforces CHECK) |
| Optimistic locking | **None** (no `@Version`) | `inventory` (DEBT-03: `reserve` reads then writes, so concurrent orders can oversell) |

`InventoryService.reserve` checks availability in code and then increments `reserved` with no lock or version, and `confirm` can drive `quantity` negative if called without a prior reserve; the database would accept both.

## Domain rules found in the data layer

| Rule | Where | Enforced by |
|------|-------|-------------|
| A stock reservation needs `available >= quantity` | `InventoryService.reserve`, `OrderService.placeOrder` step 2 | Application code only, race-prone |
| Order total = sum(unit price x quantity) | `placeOrder` step 2 | Application code only |
| Order status flow PENDING to CONFIRMED (or CANCELLED) | `placeOrder` | Code; SHIPPED and DELIVERED are never set (OQ-006) |
| One inventory record per product | UNIQUE | Database |
| Unique buyer email | UNIQUE | Database |
| A failed payment leaves no trace | Whole `@Transactional` rolls back, so the CANCELLED save and the reservation are undone and no FAILED payment is stored | Single-database atomicity (DEBT-02, OQ-002, OQ-013) |

## Implications for the target design

1. **The single transaction is the hidden constraint.** `placeOrder` touches `inventory`, `orders`, `order_items` and `payments` in one transaction. Separating stores removes it; the cross-context decision is OQ-002.
2. **Three soft links become hard design choices.** `order_items.product_id`, `inventory.product_id` and `payments.order_id` already cross module boundaries as plain IDs. That matches an ID-only reference style between aggregates (OQ-012); only `orders.user_id` and `order_items.order_id` need rethinking (the first is a cross-context entity reference, DEBT-04; the second is inside the Order aggregate).
3. **Inventory needs a concurrency mechanism** (version column or conditional update) and CHECK-equivalent invariants wherever the target store cannot declare CHECKs.
4. **Schema must be scripted.** There is no migration history; the target needs versioned schema definitions (DEBT-09) and a decision whether any data exists (OQ-011).
5. **Money type.** `BigDecimal` with Hibernate's default precision and scale (derived: DECIMAL(38,2)) and no currency; currency is OQ-007.

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-011 | Is there production data to migrate (schema is create-drop)? | unasked |
| OQ-012 | Cross-context references as ID-only, no cross-context FK? | unasked |
| OQ-013 | Persist failed payment attempts and cancelled orders? | unasked |

Related, recorded earlier: OQ-002 (atomicity across stores), OQ-003 (points and notifications in scope), OQ-006 (shipping), OQ-007 (currency). Full text and options are in `work/context.md`.
