---
title: "Actors, Roles and Permissions — ec-monolith"
schema_version: 1
phase: "Phase 1: Analysis"
skill: analyze
generated_at: "2026-11-15T21:56:17Z"
input_files:
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/codebase-structure.md
  - src/main/java/com/example/ec/config/SecurityConfig.java
  - src/main/java/com/example/ec/user/UserService.java
  - src/main/java/com/example/ec/user/UserController.java
  - src/main/java/com/example/ec/order/OrderController.java
  - src/main/java/com/example/ec/catalog/ProductController.java
  - src/main/java/com/example/ec/config/DataLoader.java
---

# Actors, Roles and Permissions — ec-monolith

## ELI5 — the short version

Think of it as a shop with only one lock on the front door (an analogy): anyone with a key can
walk into every room, including the stockroom and other customers' receipts, and the manager's
office has no lock at all. The system knows two kinds of people — customers and an administrator —
but almost never checks which one is asking.

**What it means for you**
- Anyone on the internet can reach the administrator pages without signing in.
- Any signed-in customer can read other customers' orders and account details, including the
  stored password fingerprint.
- Any signed-in customer can add products to the shop, even though that is meant for staff.
- A customer can place an order in someone else's name by sending a different customer number.

**What you are asked to decide**
- OQ-005: whether only administrators may add products.
- OQ-006: who moves an order to shipped and delivered, if that is in scope.
- OQ-004: whether the buyer role is named "Customer" or "User".
- OQ-008: whether people may look at products without signing in.

## Actors

| ID | Actor | Kind | How identified | Evidence |
|----|-------|------|----------------|----------|
| ACT-01 | Anonymous visitor | Human, unauthenticated | No credentials | `SecurityConfig.java:20-23` permitAll rules |
| ACT-02 | Customer | Human, authenticated | HTTP Basic with e-mail + password; role `CUSTOMER` | `UserService.register` sets `Role.CUSTOMER` (`UserService.java:31`) |
| ACT-03 | Administrator | Human, authenticated | HTTP Basic; role `ADMIN`; one seeded account `admin@example-ec.com` | `DataLoader.java:45-47`, `AppConstants.ADMIN_EMAIL` |
| ACT-04 | Payment service provider | External system | API key (`AppConstants.PAYMENT_API_KEY`) | `PaymentGateway.charge` (mocked) |
| ACT-05 | Mail server | External system | SMTP credentials (`AppConstants.SMTP_*`) | Referenced in `sendOrderConfirmationEmail`; never connected |
| ACT-06 | System bootstrap | System | Runs at start-up | `DataLoader.run` seeds users, products and stock |
| ACT-07 | Fulfilment / warehouse staff | Human, implied | None — no role exists | `OrderStatus.SHIPPED`, `DELIVERED` imply someone ships; TBD (OQ-006) |

## Roles

| Role | Authority granted | Assigned by | Who holds it |
|------|-------------------|-------------|--------------|
| `CUSTOMER` | `ROLE_CUSTOMER` (`UserService.java:69`) | Default on every registration | Every self-registered account; seeded Alice, Bob, Carol |
| `ADMIN` | `ROLE_ADMIN` | Only by `DataLoader` setting `admin.setRole(ADMIN)`; no API assigns it | The seeded administrator |

No rule anywhere reads a role: `SecurityConfig` uses only `permitAll()` and `authenticated()`,
and there is no `hasRole`, `@PreAuthorize` or `@Secured` in the code base. The two roles are
therefore *labels*, not access control. There is no UI, so no view-level guards exist either.

## Permission matrix — as implemented

Legend: **Y** allowed, **N** denied (401), **Y!** allowed but should not be (defect).

| Endpoint | Operation | Anonymous | Customer | Admin | Enforcement | Finding |
|----------|-----------|-----------|----------|-------|-------------|---------|
| `POST /api/auth/register` | Register account | Y | Y | Y | `permitAll` (`/api/auth/**`) | Response includes password hash (SEC-07) |
| `GET /api/users/{id}` | View any user | N | Y! | Y | `authenticated` only | No ownership check (SEC-06, SEC-07) |
| `GET /api/admin/users` | Admin user list | Y! | Y! | Y | `permitAll` (`/api/admin/**`) | SEC-02 |
| `GET /api/products` | List active products | N | Y | Y | `authenticated` | Browsing requires login — intent TBD (OQ-008) |
| `GET /api/products/{id}` | View product | N | Y | Y | `authenticated` | Inactive products visible |
| `GET /api/products/search` | Search products | N | Y | Y | `authenticated` | SQL injection (SEC-01) |
| `POST /api/products` | Register product | N | Y! | Y | `authenticated` | Labelled "管理者用" (admin only); OQ-005 |
| `POST /api/orders` | Place order | N | Y! | Y | `authenticated` | `userId` from body, not from the principal: a customer can order as another user (SEC-06) |
| `GET /api/orders/{id}` | View order | N | Y! | Y | `authenticated` | IDOR — any order (SEC-06) |
| `GET /api/orders?userId=` | Order history | N | Y! | Y | `authenticated` | Any user's history (SEC-06) |
| `/swagger-ui/**`, `/api-docs/**` | API documentation | Y | Y | Y | `permitAll` | Exposes full API surface (SEC-08) |

Write operations with no endpoint at all: stock maintenance (`InventoryService.setStock`), order
cancellation, shipping, refund, product update/deactivation, role assignment.

## Permission matrix — intended (derived)

Derived from Swagger labels ("管理者用", "自分の注文履歴"), `[BUG]`/`[SECURITY]` comments and the
README. Rows whose intent the code does not state are marked TBD.

| Capability | Anonymous | Customer | Admin | Basis |
|------------|-----------|----------|-------|-------|
| Register account | Y | — | — | Public sign-up (`/api/auth/**`) |
| View / search catalog | TBD (OQ-008) | Y | Y | Login is required today; whether anonymous browsing is intended is not stated anywhere |
| Register product (catalog management) | N | TBD (OQ-005) | Y | Label "商品登録（管理者用）" (`ProductController.java:43`) |
| Place order | N | Own account only | — | Order must belong to the authenticated principal |
| View order / order history | N | Own orders only | All | `[BUG]` comment `OrderController.java:43`, label "自分の注文履歴一覧" |
| View user | N | Own profile only | All | `[DEBT]` comment `UserController.java:36` |
| Admin user list | N | N | Y | `[SECURITY]` comment `UserController.java:40` "should require ROLE_ADMIN" |
| Ship / deliver order | N | N | TBD (OQ-006) | Statuses exist, no actor or endpoint |
| Maintain stock | N | N | TBD (OQ-005) | `setStock` exists without an endpoint; nothing states who may call it |

## Gaps between implemented and intended

| # | Gap | Rows affected | Linked finding |
|---|-----|---------------|----------------|
| G-01 | Roles are never evaluated; authorization is "logged in or not" | all authenticated rows | SEC-06 |
| G-02 | Admin endpoints are `permitAll` | `/api/admin/**` | SEC-02 |
| G-03 | No object-level ownership checks on orders and users | `GET /api/orders/{id}`, `GET /api/orders`, `GET /api/users/{id}` | SEC-06 |
| G-04 | Acting user taken from request data instead of the principal | `POST /api/orders`, `GET /api/orders` | SEC-06 |
| G-05 | Catalog management open to customers | `POST /api/products` | OQ-005 |
| G-06 | No way to grant or revoke ADMIN | role assignment | — |
| G-07 | Implied fulfilment actor has no role | SHIPPED / DELIVERED | OQ-006 |
| G-08 | Entities with secrets returned to callers | register, view user | SEC-07 |

```mermaid
flowchart LR
    Anon["Anonymous visitor"] --> Reg["Register"]
    Anon --> AdminEP["Admin user list (open: defect)"]
    Cust["Customer"] --> Browse["Browse / search catalog"]
    Cust --> Place["Place order"]
    Cust --> Own["View orders / users (any: defect)"]
    Cust --> AddProd["Register product (OQ-005)"]
    Admin["Administrator"] --> Browse
    Admin --> AddProd
    Admin --> AdminEP
    Place --> PSP["Payment service provider"]
    Place -.-> Mail["Mail server (stub)"]
```

## Open Questions

| ID | Question | Status |
|----|----------|--------|
| OQ-004 | Should the buyer be called "Customer" or "User" in the target model? | unasked |
| OQ-005 | Is registering a product restricted to administrators? | unasked |
| OQ-006 | Are shipping and delivery in scope, and which actor performs them? | unasked |
| OQ-008 | May anonymous visitors browse and search the catalog without signing in? | unasked |
