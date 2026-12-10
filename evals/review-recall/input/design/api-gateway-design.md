---
title: "API Gateway Design - ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-api
generated_at: "2026-11-16T00:30:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/transformation-plan.md
  - reports/03_design/adr/adr-011-service-split-five-services-two-conditional.md
  - reports/03_design/adr/adr-012-checkout-shared-cluster-one-phase-commit.md
  - reports/01_analysis/actors-roles-permissions.md
  - reports/03_design/api-specifications/openapi/
  - work/context.md
---

# API Gateway Design - ec-monolith

## ELI5 — the short version

Think of the gateway as the shop's single front door with a doorman (an analogy). Every visitor
comes through it; the doorman checks the visitor's pass, sends them to the right counter, and turns
people away when too many arrive at once. Back-office doors between the counters are not reachable
from the street at all. While the old shop is being rebuilt, the doorman also sends visitors to the
old counters for anything not moved yet, so customers never notice the move.

**What it means for you**
- One public address for everything; the internal checkout steps can never be called from outside.
- Every request except sign-up needs a valid sign-in token; administrator pages need the administrator role.
- The old addresses keep working during the move and are switched over one service at a time.
- Request limits protect checkout and sign-up from abuse; the exact numbers are still to be agreed.

**What you are asked to decide**
- OQ-031: the timeout and rate-limit numbers (working values are proposed).
- OQ-008: whether people may look at products without signing in (today: no).

## Responsibilities

| Concern | Gateway | Service |
|---------|---------|---------|
| TLS termination | yes (public HTTPS) | mTLS inside the cluster |
| Token validation (signature, issuer, audience, expiry) | yes, against the identity provider's JWKS | yes again (defence in depth); the service enforces scopes and ownership |
| Function-level authorization (scope per route) | coarse: route requires one of the scopes in the OpenAPI `security` | authoritative: per operation |
| Object-level authorization (IsOwnedBy, stored client id on replay) | no | yes - never delegated to the gateway |
| Rate limiting | yes | no |
| Request size limit | 64 KiB body, 8 KiB headers | schema `maxItems` / `maxLength` |
| Header hygiene | strips `X-ScalarDB-Transaction-Id` and any `X-Forwarded-*` from external requests; injects `traceparent` when absent | reads `traceparent` into `trace_id` |
| Error format | gateway-generated errors (401, 403, 404 for unknown routes, 413, 429, 503) are Problem Details with registered types (problem-types.md) | Problem Details |
| API documentation | not exposed publicly (legacy `/swagger-ui/**` was public, SEC-08) | served only inside the cluster |
| CORS | none - no browser UI exists | - |

## Routing - target

| Public route (prefix `/api/v1`) | Service | OpenAPI | Gateway scope check |
|---------------------------------|---------|---------|---------------------|
| `/orders`, `/orders/{orderId}` | order-service | order-service.yaml | orders:write / orders:read |
| `/orders/{orderId}/shipment`, `/orders/{orderId}/delivery` | order-service | order-service.yaml | orders:admin (conditional, OQ-006) |
| `/products`, `/products/{productId}` | catalog-service | catalog-service.yaml | catalog:read (anonymous TBD (OQ-008)) |
| `/admin/products/**` | catalog-service | catalog-service.yaml | catalog:admin |
| `/stock-records/{productId}/availability` | inventory-service | inventory-service.yaml | inventory:read |
| `/admin/stock-records/**` | inventory-service | inventory-service.yaml | inventory:admin |
| `POST /customers` | customer-service | customer-service.yaml | none (public registration), per-IP limit |
| `/customers/me` | customer-service | customer-service.yaml | customers:self |
| `/admin/customers/**` | customer-service | customer-service.yaml | customers:admin |
| `/internal/**` | - | - | **never routed**: the gateway returns 404 `not-found`; internal operations (`http://<service>.internal/internal/v1/...`) are reachable only inside the cluster network (network policy: order-service may call inventory, payment and catalog internals; payment-service may call order-service `settleCheckout`) |

Login and token issuance are the identity provider's OIDC endpoints, routed to it directly; they
are not part of these contracts.

## Routing - strangler during migration

The gateway is the strangler façade of `transformation-plan.md`. Until a service is extracted, its
target route is forwarded to the monolith; legacy routes are forwarded unchanged until their
clients move. Each switch is one routing change.

| Legacy route | Target operation | Note |
|--------------|------------------|------|
| `POST /api/orders` (body `userId`, `items`, `cardNumber`) | `placeOrder` | breaking: customer from the token, `Idempotency-Key` required, `paymentMethodToken` instead of the card number (TBD (OQ-032)); no adapter translates the legacy body |
| `GET /api/orders/{id}` | `getOrder` | ownership now enforced (legacy IDOR, SEC-06) |
| `GET /api/orders?userId=` | `listMyOrders` | `userId` dropped; caller's own orders only |
| `GET /api/products` | `listProducts` | paginated |
| `GET /api/products/{id}` | `getProduct` | inactive products hidden |
| `GET /api/products/search?keyword=` | `listProducts?keyword=` | parameter bound, length-limited (SEC-01) |
| `POST /api/products` | `registerProduct` (`/admin/products`) | admin only (BR-16, TBD (OQ-005)) |
| `POST /api/auth/register` | `registerCustomer` | no password hash in the response (SEC-07) |
| `GET /api/users/{id}` | `getMyProfile` (self) or `getCustomer` (admin) | legacy IDOR removed |
| `GET /api/admin/users` | `listCustomers` | now requires ADMIN (legacy was public, SEC-02) |
| `/swagger-ui/**`, `/api-docs/**` | - | blocked at the public gateway (SEC-08) |

Legacy routes are retired once their last client has moved; the routing table is the inventory a
review uses to confirm no undocumented route remains reachable.

## Authentication

- Identity provider: a standard OIDC server (ADR-002); product chosen by design-security /
  design-infrastructure.
- Access token: JWT, `sub` = customer id (ADR-003), role claim CUSTOMER or ADMIN mapped to the
  scopes listed in each OpenAPI `userAuth` scheme. Self-registration grants CUSTOMER only (BR-02).
- Service-to-service: OAuth2 client credentials per service plus mTLS; the client id is the
  principal stored with idempotency and reservation records.

## Rate limiting

Working values, TBD (OQ-031):

| Scope | Limit | Key |
|-------|-------|-----|
| Authenticated requests | 60 per minute | token `sub` |
| `placeOrder` | 10 per minute | token `sub` |
| `registerCustomer` | 20 per minute | client IP |
| Admin routes | 120 per minute | token `sub` |

Exceeding a limit returns 429 `rate-limited` with `Retry-After`.

## Timeouts at the gateway

The gateway timeout for a route is the operation's `x-timeout-ms` plus 1 second, so the service
answers with its own Problem Details before the gateway gives up: placeOrder 16 s, admin commands
6 s, reads 3 s (all TBD (OQ-031)). The gateway never retries a non-idempotent request; it may retry
a GET once on connection failure.

## Open questions

| ID | Question | Status |
|----|----------|--------|
| OQ-031 | Timeout, retry and rate-limit budgets | unasked |
| OQ-008 | Anonymous catalog reads | unasked |
| OQ-005 | Product and stock maintenance admin-only | unasked |
| OQ-032 | Card data path (token vs card number) | unasked |
