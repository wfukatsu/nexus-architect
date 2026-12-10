---
title: "API Style Decisions"
schema_version: 1
phase: "Phase 3: Design"
skill: design-api
eli5: false
input_files:
  - reports/03_design/api-style-decisions.json
canonical_source: reports/03_design/api-style-decisions.json
source_sha256: 42f9ea6c45c8f0132e23fafc63a28cab98d2d7408374ee135bf5ae996ca9ea7a
---

This report is generated from `api-style-decisions.json`. Do not edit it directly.

| Surface | Style | GraphQL provider | Native exposure | Framework | Data access | Transaction | Approval |
|---|---|---|---|---|---|---|---|
| order-public | rest | not-applicable | none | Spring MVC (Spring Boot 3.x, Java 17 per the legacy stack) | ScalarDB Cluster client (Microservice Transaction API, CRUD) on namespace ordering | placeOrder coordinates global transactions TX-001 (reserve) and TX-002 (settle) (shared cluster, ADR-012, scalardb-transaction.md) around the external charge TX-003; ship/deliver local TX-008 | not-required |
| catalog-public | rest | not-applicable | none | Spring MVC | ScalarDB Cluster client on namespace catalog (local transactions only, scalardb-schema.md) | local transactions; registerProduct writes product + outbox row (TX-006) | not-required |
| customer-public | rest | not-applicable | none | Spring MVC | ScalarDB Cluster client on namespace customer; identity provider admin API for accounts | identity-provider account creation (external, idempotent on e-mail) then local transaction | not-required |
| inventory-public | rest | not-applicable | none | Spring MVC | ScalarDB Cluster client on namespace inventory | local transactions; setOnHandQuantity guarded by If-Match version | not-required |
| checkout-internal | rest | not-applicable | none | Spring MVC | ScalarDB Cluster client (Microservice Transaction API) on namespaces inventory, payment, catalog | TX-001 / TX-002 branches joined by global transaction id, never committed by the participant (shared cluster, ADR-012); submitProviderCharge outside any transaction (TX-003); settleCheckout coordinates TX-002 for the reconciler (TX-004); refundPayment local | not-required |
| ordering-events | asyncapi | not-applicable | none | Outbox relay (Spring Boot) publishing to the broker; consumers in notification-service / loyalty-service (conditional, OQ-003) | outbox rows in ScalarDB namespace ordering, written in the same transaction as the state change | transactional outbox (ADR-013); consumers run local transactions (TX-007) | not-required |

## Decision Evidence: order-public

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Public REST via the API gateway: /api/v1/orders (order-service.yaml) |
| `application_framework` | Spring MVC (Spring Boot 3.x, Java 17 per the legacy stack) |
| `consumers` | Customer (ACT-02) through any HTTP client<br>Administrator (ACT-03) for lifecycle commands |
| `operations` | placeOrder<br>listMyOrders<br>getOrder<br>shipOrder<br>deliverOrder |
| `selected_style` | rest |
| `client_variability` | low - one order representation, fixed command shapes; no UI with divergent views |
| `cache_needs` | none for commands; private, no-store for order reads (personal data) |
| `security_model` | OIDC bearer JWT validated at the gateway and again in the service; scopes orders:write/read (CUSTOMER), orders:admin (ADMIN); IsOwnedBy(token sub) object check, 404 on foreign orders |
| `transport` | HTTPS/JSON through the gateway; application/problem+json errors |
| `execution_model` | Spring MVC, blocking, one request thread per call; provider wait bounded by the placeOrder budget (TBD (OQ-031)) |
| `data_access` | ScalarDB Cluster client (Microservice Transaction API, CRUD) on namespace ordering |
| `transaction_model` | placeOrder coordinates global transactions TX-001 (reserve) and TX-002 (settle) (shared cluster, ADR-012, scalardb-transaction.md) around the external charge TX-003; ship/deliver local TX-008 |
| `operational_readiness` | standard Spring MVC observability; OpenAPI request validation in contract tests; idempotency records for retry safety |
| `rejected_alternatives` | graphql: rejected - no UI or third-party client exists (REST-only consumers, analyze-ui skipped), so there is no consumer variability in projections; placeOrder is a command needing explicit retry/status semantics (Idempotency-Key, 409/422/503); the database (ScalarDB) is not a factor in this choice<br>grpc: rejected - external clients, gateway and browser tooling expect HTTP/JSON<br>hybrid: rejected - no flexible read workload to justify a second surface and parity testing |
| `requirement_ids` | BR-03<br>BR-04<br>BR-06<br>BR-07<br>BR-08<br>BR-09<br>BR-14<br>BR-18<br>BR-19<br>AGG-001<br>STM-001<br>ADR-003<br>ADR-012 |
| `rationale` | Fixed command-oriented checkout with money movement needs explicit HTTP retry and status semantics; REST matches the legacy surface for strangler routing (api-gateway-design.md) |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |

## Decision Evidence: catalog-public

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Public REST via the API gateway: /api/v1/products and /api/v1/admin/products (catalog-service.yaml) |
| `application_framework` | Spring MVC |
| `consumers` | Customer (ACT-02)<br>Administrator (ACT-03)<br>Anonymous visitor only if OQ-008 opens reads |
| `operations` | listProducts<br>getProduct<br>registerProduct<br>updateProduct<br>deactivateProduct |
| `selected_style` | rest |
| `client_variability` | low - one product representation; filters and sort are a fixed allow-list |
| `cache_needs` | product reads cacheable (ETag on getProduct; short max-age at the gateway once OQ-008 decides public reads) |
| `security_model` | OIDC bearer JWT; catalog:read (authenticated, TBD (OQ-008)); catalog:admin for maintenance (ADMIN, TBD (OQ-005)); keyword bound as a parameter (SEC-01) |
| `transport` | HTTPS/JSON through the gateway |
| `execution_model` | Spring MVC, blocking |
| `data_access` | ScalarDB Cluster client on namespace catalog (local transactions only, scalardb-schema.md) |
| `transaction_model` | local transactions; registerProduct writes product + outbox row (TX-006) |
| `operational_readiness` | HTTP caching via ETag; contract tests; rate limits at the gateway |
| `rejected_alternatives` | graphql: rejected - no UI or third-party client exists (REST-only consumers, analyze-ui skipped), so there is no consumer variability in projections; the catalog read is a simple list/detail with one projection, and HTTP/CDN caching matters more than field selection; the database (ScalarDB) is not a factor in this choice<br>grpc: rejected - public clients<br>hybrid: rejected - no aggregated view across resources |
| `requirement_ids` | BR-03<br>BR-06<br>BR-16<br>ADR-007<br>ADR-008 |
| `rationale` | Simple resource reads benefit from HTTP caching and URL semantics; admin commands are fixed and need idempotency/precondition semantics |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |

## Decision Evidence: customer-public

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Public REST via the API gateway: /api/v1/customers and /api/v1/admin/customers (customer-service.yaml) |
| `application_framework` | Spring MVC |
| `consumers` | Anonymous visitor registering (ACT-01)<br>Customer (ACT-02)<br>Administrator (ACT-03) |
| `operations` | registerCustomer<br>getMyProfile<br>getCustomer<br>listCustomers |
| `selected_style` | rest |
| `client_variability` | low - one profile representation |
| `cache_needs` | none - personal data, no-store |
| `security_model` | registerCustomer public by design with per-IP rate limit; customers:self (CUSTOMER, token sub); customers:admin (ADMIN, BR-15); no credential fields in any response (SEC-07); login itself is the identity provider&#x27;s OIDC endpoint, not this API |
| `transport` | HTTPS/JSON through the gateway |
| `execution_model` | Spring MVC, blocking; identity-provider call bounded by the registration budget (TBD (OQ-031)) |
| `data_access` | ScalarDB Cluster client on namespace customer; identity provider admin API for accounts |
| `transaction_model` | identity-provider account creation (external, idempotent on e-mail) then local transaction |
| `operational_readiness` | contract tests; registration abuse limited at the gateway |
| `rejected_alternatives` | graphql: rejected - no UI or third-party client exists (REST-only consumers, analyze-ui skipped), so there is no consumer variability in projections; registration is a single command and profile reads have one shape; the database (ScalarDB) is not a factor in this choice<br>grpc: rejected - public clients<br>hybrid: rejected - nothing to aggregate |
| `requirement_ids` | BR-01<br>BR-02<br>BR-14<br>BR-15<br>ADR-002<br>ADR-003 |
| `rationale` | Small fixed command and read set with explicit status semantics (409 email-already-registered, 422 key reuse) |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |

## Decision Evidence: inventory-public

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Public REST via the API gateway: /api/v1/stock-records and /api/v1/admin/stock-records (inventory-service.yaml) |
| `application_framework` | Spring MVC |
| `consumers` | Customer (ACT-02) availability reads<br>Administrator (ACT-03) stock maintenance |
| `operations` | getStockAvailability<br>getStockRecord<br>setOnHandQuantity |
| `selected_style` | rest |
| `client_variability` | low - buyer view and admin view are two fixed representations |
| `cache_needs` | availability is volatile - no shared cache; admin reads carry ETag for If-Match |
| `security_model` | inventory:read (authenticated, TBD (OQ-008)); inventory:admin (ADMIN, TBD (OQ-005)); buyer view hides on-hand and reserved quantities |
| `transport` | HTTPS/JSON through the gateway |
| `execution_model` | Spring MVC, blocking |
| `data_access` | ScalarDB Cluster client on namespace inventory |
| `transaction_model` | local transactions; setOnHandQuantity guarded by If-Match version |
| `operational_readiness` | contract tests; optimistic precondition semantics |
| `rejected_alternatives` | graphql: rejected - no UI or third-party client exists (REST-only consumers, analyze-ui skipped), so there is no consumer variability in projections; the two projections are fixed and small; the database (ScalarDB) is not a factor in this choice<br>grpc: rejected - administrators use HTTP clients<br>hybrid: rejected - no aggregated view |
| `requirement_ids` | BR-04<br>BR-05<br>BR-15<br>BR-17<br>AGG-002 |
| `rationale` | Two fixed reads and one absolute-set command with optimistic precondition fit REST&#x27;s ETag/If-Match semantics |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |

## Decision Evidence: checkout-internal

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Cluster-internal REST at http://&lt;service&gt;.internal/internal/v1/..., never routed by the gateway: internal operations of inventory-service.yaml, payment-service.yaml, catalog-service.yaml and order-service.yaml (settleCheckout) |
| `application_framework` | Spring MVC |
| `consumers` | order-service (checkout coordinator) for inventory, payment and catalog internal operations<br>payment-service reconciler (TX-004) for order-service settleCheckout |
| `operations` | reserveStock<br>commitReservation<br>releaseReservation<br>chargePayment<br>submitProviderCharge<br>approveCharge<br>declineCharge<br>refundPayment<br>listPaymentsForOrder<br>getCheckoutSnapshot<br>settleCheckout |
| `selected_style` | rest |
| `client_variability` | none - one consumer with fixed command contracts |
| `cache_needs` | none |
| `security_model` | OAuth2 client-credentials service token with per-operation scopes plus mTLS; stored client id compared on every replay; no end-user token accepted; global transaction id header stripped at the gateway |
| `transport` | HTTP/JSON inside the cluster (mTLS); X-ScalarDB-Transaction-Id header carries the global transaction id |
| `execution_model` | Spring MVC, blocking; branch handlers end their branch exactly once |
| `data_access` | ScalarDB Cluster client (Microservice Transaction API) on namespaces inventory, payment, catalog |
| `transaction_model` | TX-001 / TX-002 branches joined by global transaction id, never committed by the participant (shared cluster, ADR-012); submitProviderCharge outside any transaction (TX-003); settleCheckout coordinates TX-002 for the reconciler (TX-004); refundPayment local |
| `operational_readiness` | same Spring MVC stack and Problem Details handler as the public surfaces; Pact consumer tests optional |
| `rejected_alternatives` | grpc: rejected - one consumer, low call volume, and the whole stack is Spring MVC; protobuf toolchain and a second error carrier (google.rpc.Status) add cost without a latency or streaming need<br>graphql: rejected - no UI or third-party client exists (REST-only consumers, analyze-ui skipped), so there is no consumer variability in projections; branch commands are strict, non-queryable operations; the database (ScalarDB) is not a factor in this choice<br>asyncapi (events): rejected for these edges - checkout needs synchronous replies inside one global transaction (ADR-013) |
| `requirement_ids` | BR-04<br>BR-09<br>BR-10<br>AGG-002<br>AGG-003<br>STM-002<br>ADR-006<br>ADR-009<br>ADR-012<br>ADR-013 |
| `rationale` | Synchronous branch commands inside shared-cluster global transactions (ADR-012, ADR-013) with a single caller; REST keeps one framework, one error standard and one test stack across all services |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |

## Decision Evidence: ordering-events

| Field | Value |
|---|---|
| `scalardb_backed` | True |
| `access_surface` | Broker topics ordering.order-placed.v1 and ordering.order-confirmed.v1 (ordering-events.yaml) |
| `application_framework` | Outbox relay (Spring Boot) publishing to the broker; consumers in notification-service / loyalty-service (conditional, OQ-003) |
| `consumers` | notification-service (conditional OQ-003)<br>loyalty-service (conditional OQ-003)<br>Fulfilment (conditional OQ-006) |
| `operations` | publishOrderPlaced<br>publishOrderConfirmed |
| `selected_style` | asyncapi |
| `client_variability` | low - published language fixed by domain-event-catalog.json |
| `cache_needs` | not applicable |
| `security_model` | broker credentials per service; only the outbox relay writes ordering.* topics; consumers hold read ACLs |
| `transport` | message broker (protocol binding per design-infrastructure) |
| `execution_model` | asynchronous, at-least-once; consumers idempotent on orderId + eventType |
| `data_access` | outbox rows in ScalarDB namespace ordering, written in the same transaction as the state change |
| `transaction_model` | transactional outbox (ADR-013); consumers run local transactions (TX-007) |
| `operational_readiness` | relay lag and dead-letter monitoring (design-observability) |
| `rejected_alternatives` | rest webhooks / synchronous calls: rejected - reaction edges must never fail or slow checkout (BR-13, ADR-004)<br>graphql subscriptions: rejected - consumers are services, not interactive clients |
| `requirement_ids` | BR-12<br>BR-13<br>ADR-004<br>ADR-013 |
| `rationale` | Reaction edges are eventual and fan out to several optional consumers; the event catalog is the published language |
| `graphql_provider` | not-applicable |
| `native_exposure` | none |
| `approval` | not-required |
| `pinned_product` | ScalarDB Cluster - TBD (OQ-026); working assumption ADR-014 (proposed) |
| `pinned_release` | TBD (OQ-026) - working assumption 3.20 per ADR-014 (proposed); not in work/version-decisions.json |
| `contracted_edition` | TBD (OQ-026) - working assumption Enterprise Standard per ADR-014 (proposed) |
| `control_evidence` | {} |
