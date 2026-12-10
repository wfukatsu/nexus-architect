---
title: "Current-State ER Diagram — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze-data-model
generated_at: "2026-11-15T22:10:00Z"
input_files:
  - reports/01_analysis/data-model-analysis.md
  - src/main/java/com/example/ec
---

# Current-State ER Diagram — ec-monolith

## ELI5 — the short version

Think of this as the floor plan of the shop's six filing cabinets (an analogy). It shows which cabinet holds what and which ones are tied together with a checked string and which only carry a note with a number written on it. Solid lines are links the database checks. Dotted lines are numbers the code is trusted to keep correct.

- Two links are enforced by the database: order to user, and order line to order.
- Three links are only numbers in a column: order line to product, stock to product, payment to order.
- The diagram is derived from code annotations, because no schema script or live database exists.
- Anything not drawn here (points, notifications) is not stored today.

What you are asked to decide:
- OQ-012: whether the number-only links stay number-only in the target.
- OQ-011: whether existing production data needs to be carried over.

## Diagram

Physical names and types are derived from annotations and Hibernate/MySQL defaults, not observed in a database. `FK` marks a database-enforced foreign key; `REF` marks a reference with no database constraint.

```mermaid
erDiagram
    USERS ||--o{ ORDERS : "places (FK user_id)"
    ORDERS ||--|{ ORDER_ITEMS : "contains (FK order_id, cascade)"
    PRODUCTS ||--o{ ORDER_ITEMS : "referenced by product_id (no FK)"
    PRODUCTS ||--o| INVENTORY : "stocked as product_id (unique, no FK)"
    ORDERS ||--o{ PAYMENTS : "paid by order_id (no FK)"

    USERS {
        bigint id PK
        varchar email UK "NOT NULL"
        varchar password_hash "NOT NULL"
        varchar name "NOT NULL"
        enum role "CUSTOMER or ADMIN, nullable"
        datetime created_at "nullable"
    }
    PRODUCTS {
        bigint id PK
        varchar name "NOT NULL"
        varchar description "length 2000"
        decimal price "NOT NULL"
        varchar category "free text"
        bit active "default true"
    }
    INVENTORY {
        bigint id PK
        bigint product_id UK "REF products, NOT NULL"
        int quantity "NOT NULL"
        int reserved "NOT NULL, default 0"
    }
    ORDERS {
        bigint id PK
        bigint user_id FK "NOT NULL"
        enum status "PENDING CONFIRMED SHIPPED DELIVERED CANCELLED"
        decimal total_amount "NOT NULL"
        datetime created_at
        datetime updated_at
    }
    ORDER_ITEMS {
        bigint id PK
        bigint order_id FK "NOT NULL"
        bigint product_id "REF products, NOT NULL"
        varchar product_name "snapshot, NOT NULL"
        int quantity "NOT NULL"
        decimal unit_price "snapshot, NOT NULL"
    }
    PAYMENTS {
        bigint id PK
        bigint order_id "REF orders, NOT NULL"
        decimal amount "NOT NULL"
        enum status "PENDING SUCCESS FAILED REFUNDED"
        varchar card_last_four
        datetime created_at
    }
```

## Reading notes

| Observation | Detail |
|-------------|--------|
| Enforced links | `orders.user_id` and `order_items.order_id` only |
| Unenforced links | `order_items.product_id`, `inventory.product_id`, `payments.order_id` |
| Derived value not stored | `available = quantity - reserved` (Inventory, code only) |
| No indexes beyond PK, UNIQUE and FK | `payments.order_id`, `products.category` and `products.active` are unindexed |
| Not in the model | Loyalty points and notifications are logged only (OQ-003) |
| Module ownership | users: user; products: catalog; inventory: inventory; orders and order_items: order; payments: payment |
