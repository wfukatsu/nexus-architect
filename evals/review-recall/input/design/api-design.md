---
title: "API Design - ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-api
generated_at: "2026-11-16T00:30:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/scalardb-transaction.md
  - reports/03_design/scalardb-schema.md
  - reports/03_design/adr/adr-012-checkout-shared-cluster-one-phase-commit.md
  - reports/03_design/adr/adr-013-sync-commands-and-outbox-events-per-edge.md
  - reports/03_design/adr/adr-014-scalardb-cluster-enterprise-standard-3-20.md
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/state-machines/state-machine-manifest.json
  - reports/03_design/domain-event-catalog.json
  - reports/01_analysis/actors-roles-permissions.md
  - reports/01_analysis/ubiquitous-language.md
  - src/main/java/com/example/ec/order/OrderController.java
  - src/main/java/com/example/ec/catalog/ProductController.java
  - src/main/java/com/example/ec/user/UserController.java
  - work/context.md
---

# API Design - ec-monolith

## ELI5 — the short version

Think of each service as a shop counter with a printed menu (an analogy): the menu lists every
request the counter accepts, what you get back, and every way it can say "no", in a fixed set of
reasons. Nothing that is not on the menu is served. Checkout is a small set of fixed requests, so
we use plain web requests everywhere rather than a flexible query language; announcements such as
"order confirmed" go out on a notice board that other counters read.

**What it means for you**
- A customer can only see and place their own orders; the order number of someone else gives "not found".
- Pressing "buy" twice, or retrying after a lost connection, never creates a second order or a second charge.
- Every failure has a named reason (out of stock, card declined, try again later), so support and apps can react correctly.
- The full card number never reaches our servers once the payment company's card token is adopted.

**What you are asked to decide**
- OQ-034: approve the API style and the error standard (ADR-019, ADR-020).
- OQ-031: how long each request may take, how often clients may retry, and the request limits.
- OQ-032: send a card token from the payment company instead of the card number.
- OQ-033: what a buyer sees when the card is declined or the payment company is slow.

## Scope and inputs

- Legacy path; no product pipeline output (`reports/03_domain/api-design.md` and
  `reports/04_quality/sla.md` do not exist), so the inventory is derived from the service catalog
  of `target-architecture.md`, the aggregate and state-machine manifests, the domain event catalog,
  the legacy controllers, and the transaction design of `scalardb-transaction.md` (TX-001 to TX-008).
- No learned rules apply (`learned_rules.py list scope=design-api` returned none).
- ScalarDB release and edition are not pinned: TBD (OQ-026); design-scalardb's working assumption
  is ScalarDB Cluster 3.20 Enterprise Standard (ADR-014, proposed). The contracts depend only on the
  Microservice Transaction API's branch model (begin / join by id / end / commit by the coordinator),
  which ADR-012 and ADR-014 state for 3.19 and later; the OKF bundle is not checked out in this
  environment, so no further release-specific claim is made.

## Deliverables

| File | Content |
|------|---------|
| `api-style-decisions.json` / `.md` | Canonical style per surface (6 surfaces) and its generated view |
| `api-specifications/openapi/order-service.yaml` | 6 operations (5 public, 1 internal: settleCheckout) |
| `api-specifications/openapi/inventory-service.yaml` | 6 operations (3 public, 3 internal branch) |
| `api-specifications/openapi/payment-service.yaml` | 6 internal operations |
| `api-specifications/openapi/catalog-service.yaml` | 6 operations (5 public, 1 internal) |
| `api-specifications/openapi/customer-service.yaml` | 4 operations |
| `api-specifications/asyncapi/ordering-events.yaml` | 2 channels (OrderPlaced, OrderConfirmed) |
| `api-specifications/graphql/graphql-inventory.md` | Empty inventory (no GraphQL surface) |
| `api-specifications/problem-types.md` | 23 problem types and the ScalarDB exception mapping |
| `api-specifications/operation-contracts.md` | Per-operation authorization, idempotency, replay authorization, budget, transaction, traces |
| `api-gateway-design.md` | Routing (target and strangler), authentication, rate limits |
| `adr/adr-019-…`, `adr/adr-020-…` | API style; error standard |

No gRPC surface was adopted, so `api-specifications/grpc/` is not created.

## API style per surface

Canonical source: `api-style-decisions.json` (ADR-019). Summary:

| Surface | Style | Consumers | Why |
|---------|-------|-----------|-----|
| `order-public` | REST | Customer, Administrator | Fixed checkout command with money movement; explicit retry and status semantics |
| `catalog-public` | REST | Customer, Administrator | Simple list/detail reads that benefit from HTTP caching; fixed admin commands |
| `customer-public` | REST | Visitor, Customer, Administrator | Small fixed command and read set |
| `inventory-public` | REST | Customer, Administrator | Two fixed views and one absolute-set command with `If-Match` |
| `checkout-internal` | REST (internal) | order-service; payment-service reconciler for settleCheckout | Synchronous branch commands inside shared-cluster global transactions (ADR-012, ADR-013); same stack as the public surfaces |
| `ordering-events` | AsyncAPI | Notification, Loyalty, Fulfilment (all conditional) | Eventual reaction edges through the outbox (ADR-013) |

GraphQL was rejected on every surface because there is no UI or client with divergent projections,
not because of the database. The ScalarDB native GraphQL interface is not exposed
(`native_exposure: none` everywhere), so no approval registry is needed.

## Project-wide conventions

| Concern | Convention |
|---------|------------|
| Base path and versioning | Public operations: server `https://api.ec-monolith.example/api/v1`. Internal operations: server `http://<service>.internal`, paths `/internal/v1/...` (declared per path item, so no path is advertised on both hosts). Major version in the URI; within `v1` the contract is additive-only. Removing or tightening anything, or renaming an `operationId`, is a new major version with a migration path |
| Identifiers | Application-generated UUID strings (scalardb-schema.md key strategy); `paymentId` = `<orderId>:<attemptNo>`; `customerId` = identity-provider subject |
| Money | `{amount, currency}` in minor units; currency `JPY` only - TBD (OQ-007) |
| Pagination | `limit` (1 to 100, default 20) plus opaque `cursor`; responses carry `items` and `nextCursor` (null on the last page) |
| Sorting | `sort` with an allow-listed enum per collection; `-` prefix means descending |
| Filtering | Named query parameters only (`status`, `category`, `keyword`); no free-form filter expressions |
| Errors | RFC 9457 Problem Details only (ADR-020, problem-types.md) |
| Idempotency | `Idempotency-Key` (UUID) required on every state-changing public command and on `refundPayment`; replay returns the original response with `Idempotency-Replayed: true` |
| Optimistic preconditions | Absolute-set and replace operations (`setOnHandQuantity`, `updateProduct`) require `If-Match` with the `ETag` version; mismatch is 412 |
| Authentication | OIDC JWT (`userAuth`) for public operations; OAuth2 client credentials plus mTLS (`serviceAuth`) for internal ones; `registerCustomer` is deliberately public |
| Timeouts and retries | `x-timeout-ms` and `x-retry-budget` on every operation - working values, TBD (OQ-031) |
| Tracing | `traceparent` in, `trace_id` in every Problem Details body |

## Transaction placement

Every operation is placed against `scalardb-transaction.md`; the full list is in
`operation-contracts.md`.

| Placement | Operations |
|-----------|-----------|
| Coordinator of global TX-001 (reserve) then TX-002 (settle), with TX-003 provider charge between | `placeOrder` |
| Branch participant in TX-001 (joins by `X-ScalarDB-Transaction-Id`, never commits) | `reserveStock`, `chargePayment` |
| Branch participant in TX-002 | `commitReservation`, `releaseReservation`, `approveCharge`, `declineCharge` |
| Outside any transaction (TX-003) | `submitProviderCharge` |
| Coordinator of TX-002 on the reconciler path (TX-004, called by the payment-service reconciler job) | `settleCheckout` |
| Local transaction | `shipOrder`, `deliverOrder` (TX-008), `registerProduct` (TX-006), `updateProduct`, `deactivateProduct`, `setOnHandQuantity`, `refundPayment` (TX-004 / TX-005), `registerCustomer` |
| Local read | all `get*` / `list*` operations, `getCheckoutSnapshot` (before TX-001 begins) |
| Outbox publication | `publishOrderPlaced` (TX-001), `publishOrderConfirmed` (TX-002) |

```mermaid
sequenceDiagram
    participant C as Buyer
    participant G as API gateway
    participant O as order-service
    participant K as catalog-service
    participant I as inventory-service
    participant P as payment-service
    C->>G: placeOrder (Idempotency-Key)
    G->>O: placeOrder
    O->>K: getCheckoutSnapshot
    Note over O,P: TX-001 global transaction
    O->>I: reserveStock (X-ScalarDB-Transaction-Id)
    O->>P: chargePayment (X-ScalarDB-Transaction-Id)
    O->>O: commit TX-001
    O->>P: submitProviderCharge (TX-003, no transaction)
    Note over O,P: TX-002 global transaction
    O->>I: commitReservation or releaseReservation
    O->>P: approveCharge or declineCharge
    O->>O: commit TX-002, outbox OrderConfirmed
    O-->>C: 201 CONFIRMED, 202 PENDING or 422 payment-declined
```

Responses of `placeOrder` (working assumption, TBD (OQ-033)). The "processing" answer that scalardb-transaction.md (TX-001, unknown outcome) leaves to design-api is the 503 `transaction-status-unknown` below when the commit outcome itself is unknown, and the 202 when only the provider outcome is unknown: 201 with the CONFIRMED order; 422
`payment-declined` carrying the `order_id` of the CANCELLED order (the failed attempt is kept, the
recommended answer of OQ-013); 202 with the PENDING order when the provider outcome is unknown within
the budget, settled later by the reconciler (TX-004); 409 `insufficient-stock` when TX-001 rolled
back, in which case no order exists.

`UnknownTransactionStatusException` on the commit of TX-001 or TX-002 is answered 503
`transaction-status-unknown` with `Retry-After`: placeOrder is Idempotency-Key protected and
order-service re-reads the order by its pre-generated id (scalardb-transaction.md, TX-001
"Unknown outcome"). The unprotected `setOnHandQuantity` and `updateProduct` answer 500 and name
`getStockRecord` / `getProduct` as the reconciliation read.

## Authorization

Every operation declares `security` and an `x-authorization` rule; none is blank.

| Role / principal | Operations |
|------------------|-----------|
| Anonymous (by design) | `registerCustomer` (per-IP rate limit) |
| CUSTOMER | `placeOrder`, `listMyOrders`, `getOrder` (IsOwnedBy, 404 otherwise), `getMyProfile`; reads `listProducts`, `getProduct`, `getStockAvailability` (anonymous access TBD (OQ-008)) |
| ADMIN | `registerProduct`, `updateProduct`, `deactivateProduct`, `getStockRecord`, `setOnHandQuantity` (TBD (OQ-005), restrictive default), `shipOrder`, `deliverOrder` (TBD (OQ-006)), `getCustomer`, `listCustomers` |
| order-service client | every internal operation of inventory-service, payment-service and catalog-service |
| payment-service client (reconciler) | `settleCheckout` |

Legacy defects closed in the contract: customer id comes from the token, never from the body or
query (SEC-06, ADR-003); no password hash or credential field in any response (SEC-07); the admin
list requires ADMIN (SEC-02); `keyword` is length- and character-constrained and bound as a
parameter (SEC-01); the full card number is replaced by a provider token (BR-10, SEC-05,
TBD (OQ-032)).

### Replay-branch authorization

| Operation | Replay key | Record (table) | Replay check | Foreign key |
|-----------|-----------|----------------|--------------|-------------|
| `placeOrder` | `Idempotency-Key` | `ordering.place_order_requests` (partition customer_id), written in TX-001 | lookup scoped to token sub, then IsOwnedBy on the stored order | not found for this principal, so processed as new; ownership mismatch 404 |
| `shipOrder`, `deliverOrder` | `Idempotency-Key` | `ordering.idempotency_records` | stored principal = token sub | 404 |
| `registerProduct`, `deactivateProduct` | `Idempotency-Key` | `catalog.idempotency_records` | stored principal = token sub | 404 |
| `registerCustomer` | `Idempotency-Key` | `customer.idempotency_records` | request fingerprint (includes the password) must match | 422, nothing echoed |
| `refundPayment` | `Idempotency-Key` | `payment.idempotency_records` | stored client id = caller | 404 |
| `reserveStock` | `orderId` | `inventory.stock_reservations` | caller = order-service, checked on the replay branch | 404 |
| `chargePayment` | `orderId` | `payment.payments` | caller = order-service, checked on the replay branch | 404 |
| `settleCheckout` | `orderId` | TX-002 guard re-check on `ordering.orders` / `payment.payments` / `inventory.stock_reservations` | caller = payment-service, checked before the guard | 404 |

Every record is written in the same transaction as the business write.

## Problem types

23 registered kinds (`problem-types.md`); every one is used by at least one operation and every
error response references a registered `type`. Domain kinds come from the aggregate invariants and
state-machine `reject` cells: `insufficient-stock` (StockRecord INV-2, formerly the orphan
ReservationRejected event), `on-hand-below-reserved`, `reservation-not-open`,
`illegal-status-transition` (STM-001 / STM-002), `product-unavailable` (BR-03), `payment-declined`,
`email-already-registered` (BR-01). Invariants that the schema prevents (negative quantity, total
supplied by the client, malformed `cardLastFour`) surface as `validation-failed`, because the
request schemas forbid them.

## Events

`ordering-events.yaml` has one channel per `published` event of the domain event catalog
(OrderPlaced, OrderConfirmed), with payload fields from the catalog and constraints from the order
contract. No orphan event had a channel before, so none is kept or dropped; the orphans
(ProductRegistered and others) get channels only once design-aggregate models them (OQ-021, OQ-022).

## Open items for other skills

| Owner | Item |
|-------|------|
| design-scalardb | Idempotency tables are needed for `ordering` (admin ship/deliver), `catalog`, `customer` and `payment` (refund); only the conditional `ordering.place_order_requests` exists in `scalardb-schema.md`. `placeOrder` needs it unconditionally (Idempotency-Key is required by the error standard whatever OQ-028 answers) |
| design-scalardb | `Order.cancellationReason` uses `PAYMENT_DECLINED` / `CHECKOUT_TIMEOUT` for `orders.cancel_reason` `payment-declined` / `checkout-timeout`; the schema's `insufficient-stock` reason never reaches the API because TX-001 rolls back and no order exists - confirm the mapping |
| design-scalardb | `scalardb-transaction.md` TX-001 passes `cardLastFour` into ChargePayment; this contract passes `paymentMethodToken` and receives `cardLastFour` from the provider in TX-003, then stores it in TX-002 (`approveCharge`), TBD (OQ-032) |
| design-state-machine | STM-001 / STM-002 default repeats to `reject`; with an Idempotency-Key the same request is replayed, not rejected (OQ-028, OQ-029). review-consistency item |
| design-aggregate | Consistency classes "assumed local" on confirm / cancel / reservation / charge commands contradict ADR-012 (already raised by design-microservices) |
| design-aggregate | CONFIRMED to CANCELLED, a stock-return command and an end-user cancel operation are not modelled; `refundPayment` is in the contract, conditional on OQ-017 |
| design-security | Identity-provider product, scope-to-role mapping, PCI scope (OQ-032), anonymous catalog reads (OQ-008) |

## Open questions

| ID | Question | Status | Affects |
|----|----------|--------|---------|
| OQ-031 | Timeout, retry and rate-limit budgets (no SLO input; relates to OQ-036) | unasked | `x-timeout-ms`, `x-retry-budget`, gateway limits |
| OQ-032 | Card data path: provider token or card number | unasked | PlaceOrderRequest, ChargePaymentRequest, PCI scope |
| OQ-033 | placeOrder response on decline or unknown provider outcome | unasked | placeOrder 201 / 202 / 422 |
| OQ-034 | Approve ADR-019 and ADR-020 | unasked | Status of both records |
| OQ-005 | Product and stock maintenance admin-only | unasked | catalog and inventory admin operations |
| OQ-006 | Ship / deliver in scope and by whom | unasked | `shipOrder`, `deliverOrder` (conditional) |
| OQ-007 | Currency | unasked | Money schema |
| OQ-008 | Anonymous catalog reads | unasked | `listProducts`, `getProduct`, `getStockAvailability` |
| OQ-017 | Cancellation after confirmation | unasked | `refundPayment` trigger |
| OQ-026 | ScalarDB edition and release | unasked | `pinned_release` in api-style-decisions.json |
| OQ-028, OQ-029 | Repeat handling in the state machines | unasked | replay vs 409 `illegal-status-transition` |
