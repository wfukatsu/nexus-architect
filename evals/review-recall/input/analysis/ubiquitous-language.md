---
title: "Ubiquitous Language — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze
generated_at: "2026-11-15T21:56:17Z"
input_files:
  - reports/before/ec-monolith/codebase-structure.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/ddd-readiness.md
  - README.md
  - src/main/java/com/example/ec
---

# Ubiquitous Language — ec-monolith

## ELI5 — the short version

Think of it as the shop's shared dictionary (an analogy): before anyone redesigns the shop, staff
and programmers must mean the same thing by "customer", "stock" or "confirmed". This document lists
the 42 words the shop uses, where each one lives in the code, and the places where one word means
two things or two words mean one thing.

**What it means for you**
- The person who buys is called "User" in the code and "Customer" in the role list; we need one name.
- "Quantity" means stock on the shelf in one place and units ordered in another — easy to mix up.
- "Confirm" means both "the order is paid" and "the stock has left the shelf".
- The API calls placing an order "order confirmation" although the order is only confirmed after
  payment succeeds.
- Several words (shopping cart, currency, shipment, refund) are used but have no real home in the code.

**What you are asked to decide**
- OQ-004: whether the buyer is called "Customer" or "User" in the new design.
- OQ-007: which currency prices and points are counted in.
- OQ-003 and OQ-006: whether points, notifications and shipping are real terms of the business.

## Scope and method

Terms were collected from class, field, enum and method names, Swagger `@Operation` summaries
(Japanese user-facing labels), log messages, `[DEBT]` comments, sample data and the README, then
cross-checked against each other. Each term is grouped by the business area found in
`system-overview.md`. "Code" names the primary symbol; `file:line` points to the definition.
There is no UI, so API labels stand in for the users' vocabulary.

## Term dictionary

### Identity / Customer

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-01 | Customer | A person who registers and buys. Default role of every self-registered account | `User.Role.CUSTOMER` (`User.java:31`); entity `User` | Checkout, order history. Called "User" everywhere in code (see S-01) |
| T-02 | User (account) | A registered account identified by e-mail, holding name, password hash and one role | `User` (`user/User.java`), table `users` | Authentication, ownership of orders |
| T-03 | Administrator | An account with role ADMIN; seeded once at start-up | `User.Role.ADMIN`; `DataLoader.java:45-47`; `AppConstants.ADMIN_EMAIL` | Admin endpoints, admin notification |
| T-04 | Role | The single authorization category of an account: CUSTOMER or ADMIN, granted as `ROLE_<name>` | `User.Role`, `UserService.loadUserByUsername` (`UserService.java:69`) | Spring Security authorities |
| T-05 | Registration | Creating a new customer account; rejected if the e-mail already exists | `UserService.register` (`UserService.java:22-35`); `POST /api/auth/register` "ユーザー登録" | Public sign-up |
| T-06 | E-mail (login identifier) | Unique identifier of an account and its user name for HTTP Basic login | `User.email` (unique), `UserRepository.findByEmail` | Login, duplicate check |
| T-07 | Password hash | Stored digest of the password (unsalted MD5 today) | `User.passwordHash`, `UserService.md5Hash` | Authentication (SEC-04) |

### Catalog

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-08 | Product | An item offered for sale, with name, description, price, category and active flag | `Product` (`catalog/Product.java`), table `products`; "商品" | Catalog browsing, checkout |
| T-09 | Price | The current selling price of one unit of a product | `Product.price` (`BigDecimal`) | Read at checkout into the unit price |
| T-10 | Category | Free-text grouping of products (Electronics, Peripherals, Accessories, Wearables) | `Product.category` (`String`), `findByCategory` | Search, filtering. No category entity |
| T-11 | Active product | A product that is offered for sale; only active products are listed and searched | `Product.active` (default `true`), `findByActiveTrue`, `searchProducts` `active = 1` | Listing. Never set to false by any code path |
| T-12 | Catalog | The set of products offered | package `catalog`; Swagger tag "Catalog / 商品カタログ API" | Area name |
| T-13 | Product search | Keyword match on name, description or category of active products | `ProductService.searchProducts`; "商品検索（キーワード）" | Public browsing (SEC-01) |
| T-14 | Product registration | Adding a product to the catalog; labelled admin-only | `ProductService.createProduct`; "商品登録（管理者用）" | Catalog management (OQ-005) |

### Inventory

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-15 | Inventory (stock record) | The stock position of exactly one product | `Inventory` (`inventory/Inventory.java`), table `inventory`, `productId` unique | Checkout, seeding |
| T-16 | On-hand quantity | Units physically held for a product | `Inventory.quantity` | Decreased on stock confirmation (see S-03) |
| T-17 | Reserved quantity | Units held for orders not yet confirmed | `Inventory.reserved` | Increased on reservation |
| T-18 | Available stock | Units that can still be promised: on-hand minus reserved | `Inventory.getAvailable()` (`Inventory.java:32-34`) | Stock check in `placeOrder` and `reserve` |
| T-19 | Reservation (stock reservation) | Holding units of a product for an order; rejected when available < requested | `InventoryService.reserve` (`InventoryService.java:20-30`); "在庫引き当て" | Checkout step 3 |
| T-20 | Stock confirmation | Turning a reservation into a sale: on-hand and reserved both decrease | `InventoryService.confirm` (`InventoryService.java:32-38`); "在庫確定" | Checkout step 7 (see S-04) |
| T-21 | Reservation release | Returning reserved units to available | `InventoryService.release` | Never called (DEBT-02) |
| T-22 | Insufficient stock | Business rejection when requested quantity exceeds available stock | `RuntimeException("Insufficient stock …")` in `OrderService.java:87`, `InventoryService.java:24` | Checkout failure |

### Ordering

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-23 | Order | A customer's purchase of one or more products, with status and total amount | `Order` (`order/Order.java`), table `orders`; "注文" | Checkout, history |
| T-24 | Order item (order line) | One product in an order, with a snapshot of product name and unit price and the ordered quantity | `OrderItem` (`order/OrderItem.java`), table `order_items` | Checkout |
| T-25 | Unit price (price snapshot) | The product price copied into the order line at checkout so later price changes do not alter the order | `OrderItem.unitPrice`, `OrderService.java:97` | Order total |
| T-26 | Total amount | Sum over order lines of unit price × quantity | `Order.totalAmount`; `OrderService.java:100` | Payment amount, points |
| T-27 | Place order (checkout) | Submitting a cart to create, pay and confirm an order in one step | `OrderService.placeOrder`; `POST /api/orders` "注文確定" | Customer purchase (see S-05) |
| T-28 | Cart / cart item | The list of `{productId, quantity}` submitted at checkout | request body `items`, parameter `cartItems` (`List<Map<String,Object>>`) | Only exists in a request; no cart entity |
| T-29 | Order status | Lifecycle state of an order: PENDING, CONFIRMED, SHIPPED, DELIVERED, CANCELLED | `Order.OrderStatus` (`Order.java:39`) | Only PENDING, CONFIRMED, CANCELLED are ever set |
| T-30 | Pending order | Order saved before payment | `OrderStatus.PENDING` (`OrderService.java:114`) | Transient inside checkout |
| T-31 | Confirmed order | Order whose payment succeeded | `OrderStatus.CONFIRMED` (`OrderService.java:159`) | End state of a successful checkout |
| T-32 | Cancelled order | Order whose payment was declined | `OrderStatus.CANCELLED` (`OrderService.java:144`) | Rolled back with the exception, so never persisted |
| T-33 | Order history | A customer's list of past orders | `OrderService.getOrdersByUser`; "自分の注文履歴一覧" | Customer self-service |

### Payment

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-34 | Payment | The record of a successful charge for an order: amount, status, last four card digits | `Payment` (`payment/Payment.java`), table `payments`, `orderId` | Saved after an approved charge |
| T-35 | Charge | Asking the payment provider to take the total amount from a card; approved or declined | `PaymentGateway.charge` (`PaymentGateway.java:16`) | Checkout step 5 |
| T-36 | Payment status | PENDING, SUCCESS, FAILED, REFUNDED | `Payment.PaymentStatus` (`Payment.java:29`) | Only SUCCESS is ever set |
| T-37 | Card last four | The last four digits of the card number kept for reference | `Payment.cardLastFour`; local `cardLast4` | Payment record, logs (see S-06) |
| T-38 | Payment gateway | The external payment service provider; mocked in-process (cards starting `4242` approved) | `PaymentGateway`, `AppConstants.PAYMENT_API_KEY` | External system |
| T-39 | Refund | Returning a payment to the customer | `PaymentStatus.REFUNDED` only | Not implemented |

### Loyalty and notification (stubs)

| # | Term | Definition | Code | Usage context |
|---|------|-----------|------|---------------|
| T-40 | Loyalty points | Points earned per order: integer part of total amount ÷ 100 | `OrderService.java:170` `totalAmount.intValue() / 100` | Logged only (OQ-003); unit depends on currency (OQ-007) |
| T-41 | Order confirmation e-mail | Message to the customer after a confirmed order | `OrderService.sendOrderConfirmationEmail` | Logged only (OQ-003) |
| T-42 | Admin notification | Notice of each new order to the administrator | `OrderService.notifyAdmin` | Logged only (OQ-003) |

## Terminology problems

### Synonyms — one concept, several names

| ID | Concept | Names in use | Where | Recommendation |
|----|---------|--------------|-------|----------------|
| S-01 | The buyer | `User` (entity, package, table, `userId`), `CUSTOMER` (role), "ユーザー" (API labels) | `user/*`, `Order.user`, `OrderController` | Pick one term for the buyer and keep "account" for the login identity. TBD (OQ-004) |
| S-02 | Units ordered at checkout | `items` (request), `cartItems` (parameter), `cartItem` (loop), `OrderItem` (entity) | `OrderController.java:31`, `OrderService.java:63-107` | Distinguish "cart line" (input) from "order line" (persisted) explicitly |
| S-06 | Last card digits | `cardLastFour` (field), `cardLast4` (local), `card_last4` (log key) | `Payment.java:25`, `OrderService.java:130`, `PaymentGateway.java:27` | Use `cardLastFour` throughout |
| S-07 | Amount charged | `Order.totalAmount`, `Payment.amount`, `amount` parameter of `charge` | `Order`, `Payment`, `PaymentGateway` | Same value today; keep distinct only if partial payment or refund is introduced |

### Homonyms — one name, several concepts

| ID | Name | Meanings | Where | Recommendation |
|----|------|----------|-------|----------------|
| S-03 | `quantity` | (a) on-hand stock in `Inventory.quantity`; (b) units ordered in `OrderItem.quantity` and cart items | `Inventory.java:18`, `OrderItem.java:25` | Rename (a) to on-hand quantity in the target model |
| S-04 | confirm / CONFIRMED | (a) order status after successful payment; (b) `InventoryService.confirm`, deducting reserved stock | `OrderService.java:159`, `InventoryService.java:33` | Name (b) "commit reservation" or "deduct stock" |
| S-05 | 注文確定 ("order confirmation") | API label of `POST /api/orders` covers the whole checkout, while `CONFIRMED` is only the successful end state | `OrderController.java:24` vs `Order.OrderStatus.CONFIRMED` | Call the operation "place order"; keep "confirmed" for the status |
| S-08 | `active` | Products only: offered for sale. No equivalent for users | `Product.active` | No conflict today; record the meaning before adding user deactivation |

### Concepts used but not modelled (domain-code gaps in vocabulary)

| Concept | Evidence | Gap |
|---------|----------|-----|
| Currency | Prices like 89800 (`DataLoader.java:55`), `BigDecimal` amounts | No currency field or type. TBD (OQ-007) |
| Shopping cart | Request field `items` | No persisted cart; checkout takes the cart in one request |
| Shipment / delivery | `OrderStatus.SHIPPED`, `DELIVERED` | No code sets them; no shipping address. TBD (OQ-006) |
| Refund / failed payment | `PaymentStatus.REFUNDED`, `FAILED` | Never written |
| Points balance | Points computed per order | No ledger or balance (OQ-003) |
| Money | `BigDecimal` everywhere | No value object; rounding and scale undefined |

## Glossary diagram

```mermaid
flowchart LR
    Customer["Customer (User)"] -->|"places"| Order
    Order -->|"contains"| OrderItem["Order item"]
    OrderItem -->|"snapshots price of"| Product
    Product -->|"has one"| Inventory["Inventory (on-hand, reserved)"]
    Order -->|"reserves / confirms stock in"| Inventory
    Order -->|"is paid by"| Payment
    Payment -->|"charged via"| Gateway["Payment gateway"]
    Order -.->|"earns (stub)"| Points["Loyalty points"]
    Order -.->|"triggers (stub)"| Notice["Confirmation e-mail, admin notification"]
```

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-003 | Are loyalty points and notifications in scope as features? | unasked |
| OQ-004 | Should the buyer be called "Customer" or "User" in the target model? | unasked |
| OQ-006 | Are shipping and delivery in scope? | unasked |
| OQ-007 | In which currency are prices, totals and points expressed? | unasked |
