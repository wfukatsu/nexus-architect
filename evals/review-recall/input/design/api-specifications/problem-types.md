---
title: "Problem Type Registry - ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-api
eli5: false
generated_at: "2026-11-16T00:30:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/adr/adr-012-checkout-shared-cluster-one-phase-commit.md
  - reports/03_design/aggregates/aggregate-manifest.json
  - reports/03_design/state-machines/state-machine-manifest.json
  - reports/03_design/domain-event-catalog.json
  - reports/01_analysis/actors-roles-permissions.md
  - work/context.md
---

# Problem Type Registry - ec-monolith

The enumerable set of error kinds the ec-monolith APIs can return (RFC 9457 Problem Details, rules/api/api-error-standard.md).

## Registry header

- **Base URI**: `https://problems.ec-monolith.example/problems/{slug}` - an identifier, not a promise of a live document.
- **Media type**: `application/problem+json` for every non-2xx response; no other error envelope exists in any specification.
- **Standard extension members**: `errors` (validation-failed only), `trace_id` (always), `retry_after_ms` (retry-safe problems only), `transaction_id` (transaction-status-unknown only), `order_id` (payment-declined only).
- **Non-HTTP carriers**: AsyncAPI events publish facts only and carry no problem object today; should an error message be added, it carries a `problem` object with these members and the identical `type` URI. No gRPC or GraphQL surface exists (api-style-decisions.json), so no other mapping is in force.
- **Allocation**: add the row here before using a slug anywhere; a slug is never repurposed - a retired kind is marked retired.
- **Generated together with the OpenAPI files** from one model, so every row is used by at least one operation and every `type` in the OpenAPI files has a row.

## Problem types

| # | Slug | `type` URI | HTTP status | Title | Raised when | Retry safe? | Owning service(s) |
|---|------|------------|-------------|-------|-------------|-------------|-------------------|
| 1 | `validation-failed` | https://problems.ec-monolith.example/problems/validation-failed | 400 | Request validation failed | The body, a path or query parameter, or a header violates the schema (constraint, format, unknown property, missing required field) | No - correct the request | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 2 | `idempotency-key-required` | https://problems.ec-monolith.example/problems/idempotency-key-required | 400 | Idempotency-Key header required | An operation whose contract requires `Idempotency-Key` received none | No - resend with a key | catalog-service, customer-service, order-service, payment-service |
| 3 | `unauthenticated` | https://problems.ec-monolith.example/problems/unauthenticated | 401 | Authentication required | No bearer token, or the token is expired, malformed or not issued by the identity provider | No - obtain a token | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 4 | `forbidden` | https://problems.ec-monolith.example/problems/forbidden | 403 | Operation not permitted | The caller is authenticated but lacks the role or scope the operation requires (function-level authorization); never used to hide an object | No | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 5 | `not-found` | https://problems.ec-monolith.example/problems/not-found | 404 | Resource not found | The resource does not exist, or exists but the caller may not see it (object-level authorization: 404, never 403); also the foreign-key branch of an idempotent replay | No | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 6 | `transaction-not-found` | https://problems.ec-monolith.example/problems/transaction-not-found | 404 | Global transaction not found | A branch participant cannot join the global transaction id it was given (expired or unknown; ScalarDB `TransactionNotFoundException`) | No - the coordinator rolls back and retries the whole transaction | inventory-service, payment-service |
| 7 | `transaction-conflict` | https://problems.ec-monolith.example/problems/transaction-conflict | 409 | Transaction conflict | ScalarDB OCC conflict (`CrudConflictException`, `CommitConflictException`, `PreparationConflictException`, `ValidationConflictException`) after the service's own retries are exhausted | Yes - `Retry-After` / `retry_after_ms` set | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 8 | `state-conflict` | https://problems.ec-monolith.example/problems/state-conflict | 409 | Resource state conflict | A server-side condition is not met (ScalarDB `UnsatisfiedConditionException` not caused by a client precondition), e.g. deactivating an already inactive product | No | catalog-service |
| 9 | `illegal-status-transition` | https://problems.ec-monolith.example/problems/illegal-status-transition | 409 | Illegal status transition | The state machine rejects the event in the current state (STM-001 / STM-002 `reject` cells, including repeats while OQ-028 / OQ-029 are unasked) | No | order-service, payment-service |
| 10 | `insufficient-stock` | https://problems.ec-monolith.example/problems/insufficient-stock | 409 | Insufficient stock | reserveStock finds available stock (on-hand minus reserved) below the requested quantity for at least one line (BR-04, StockRecord INV-2); the whole TX-001 rolls back, no order exists | No - re-read availability and re-decide | inventory-service, order-service |
| 11 | `reservation-not-open` | https://problems.ec-monolith.example/problems/reservation-not-open | 409 | No open reservation | commitReservation / releaseReservation finds no open reservation for the order id on a stock record (StockRecord guard) | No | inventory-service |
| 12 | `idempotency-key-in-flight` | https://problems.ec-monolith.example/problems/idempotency-key-in-flight | 409 | Original request still in progress | Same `Idempotency-Key` (or replay key) while the original request has not completed | Yes - `Retry-After` set | catalog-service, customer-service, order-service, payment-service |
| 13 | `email-already-registered` | https://problems.ec-monolith.example/problems/email-already-registered | 409 | E-mail already registered | registerCustomer with an e-mail that already has an account (BR-01) | No | customer-service |
| 14 | `precondition-failed` | https://problems.ec-monolith.example/problems/precondition-failed | 412 | Precondition failed | The `If-Match` version does not match the current version (client-supplied precondition; ScalarDB `UnsatisfiedConditionException` on the version condition) | No - re-read and re-decide | catalog-service, inventory-service |
| 15 | `idempotency-key-reuse` | https://problems.ec-monolith.example/problems/idempotency-key-reuse | 422 | Idempotency key reused with a different request | Same key (or replay key such as orderId) with a different request fingerprint | No | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 16 | `product-unavailable` | https://problems.ec-monolith.example/problems/product-unavailable | 422 | Product unavailable | placeOrder names a product that does not exist or is inactive in Catalog's checkout snapshot (BR-03) | No | order-service |
| 17 | `payment-declined` | https://problems.ec-monolith.example/problems/payment-declined | 422 | Payment declined | The provider declined the charge; the attempt is kept as Payment FAILED and the order as CANCELLED (working assumption, OQ-013 / OQ-033); `order_id` extension names the cancelled order | No - a new order with another payment method | order-service |
| 18 | `on-hand-below-reserved` | https://problems.ec-monolith.example/problems/on-hand-below-reserved | 422 | On-hand quantity below reserved quantity | setOnHandQuantity would set on-hand below the currently reserved quantity (StockRecord INV-2) | No | inventory-service |
| 19 | `rate-limited` | https://problems.ec-monolith.example/problems/rate-limited | 429 | Too many requests | The gateway rate limit for the caller or client IP is exceeded (budget TBD (OQ-031)) | Yes - `Retry-After` set | catalog-service, customer-service, inventory-service, order-service |
| 20 | `transaction-failed` | https://problems.ec-monolith.example/problems/transaction-failed | 500 | Transaction failed | Non-conflict ScalarDB failure (`CrudException`, `CommitException`, `PreparationException`, `ValidationException`, unclassified `TransactionException`); nothing was committed | No | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 21 | `transaction-status-unknown` | https://problems.ec-monolith.example/problems/transaction-status-unknown | 500 / 503 | Transaction outcome unknown | ScalarDB `UnknownTransactionStatusException` at commit: the commit may have succeeded. 503 + `Retry-After` when the operation is Idempotency-Key protected (retry with the same key); 500 without retry guidance otherwise (reconcile with the named read operation). `transaction_id` extension carried | Only when idempotency-protected (503) | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 22 | `internal-error` | https://problems.ec-monolith.example/problems/internal-error | 500 | Internal server error | Server defect, including `IllegalStateException` from ScalarDB protocol misuse (branch ended twice, open scanner); alerts | No | catalog-service, customer-service, inventory-service, order-service, payment-service |
| 23 | `service-unavailable` | https://problems.ec-monolith.example/problems/service-unavailable | 503 | Service unavailable | ScalarDB Cluster, a downstream service or the payment provider is unreachable before anything was committed | Yes - `Retry-After` set | catalog-service, customer-service, inventory-service, order-service, payment-service |

## ScalarDB exception mapping

| ScalarDB exception | Status | Slug | Where it can arise |
|--------------------|--------|------|--------------------|
| `CrudConflictException`, `CommitConflictException`, `PreparationConflictException`, `ValidationConflictException` after the service's own retries | 409 | `transaction-conflict` | every ScalarDB-writing operation |
| `UnsatisfiedConditionException` on a client `If-Match` version | 412 | `precondition-failed` | setOnHandQuantity, updateProduct |
| `UnsatisfiedConditionException` otherwise | 409 | `state-conflict` | deactivateProduct (and any server-side guard not covered by a domain slug) |
| `UnknownTransactionStatusException`, Idempotency-Key protected | 503 + `Retry-After` | `transaction-status-unknown` | placeOrder, shipOrder, deliverOrder, refundPayment, registerProduct, deactivateProduct, registerCustomer |
| `UnknownTransactionStatusException`, not protected | 500, no retry guidance | `transaction-status-unknown` | setOnHandQuantity (reconcile: getStockRecord), updateProduct (reconcile: getProduct) |
| `TransactionNotFoundException` (branch cannot join) | 404 | `transaction-not-found` | reserveStock, commitReservation, releaseReservation, chargePayment, approveCharge, declineCharge |
| `CrudException`, `CommitException`, `PreparationException`, `ValidationException`, unclassified `TransactionException` | 500 | `transaction-failed` | every ScalarDB-writing operation |
| Connectivity / ScalarDB Cluster unavailable | 503 + `Retry-After` | `service-unavailable` | every operation |
| `IllegalStateException` from protocol misuse (branch ended twice, open scanner) | 500 | `internal-error` | every operation; alerts, never filed as transaction-failed |

Branch participants never commit in the shared-cluster pattern (ADR-012), so `UnknownTransactionStatusException` arises only where a transaction is committed: order-service for TX-001 / TX-002, and the local transactions of each service. The commit of TX-001 or TX-002 surfaces on placeOrder (503, protected). The ScalarDB transaction id is read with `TransactionException#getTransactionId()`.
