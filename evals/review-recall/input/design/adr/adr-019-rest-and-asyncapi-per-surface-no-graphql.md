---
id: ADR-019
title: "REST for every synchronous surface (internal checkout branches included), AsyncAPI for Ordering's published events, no GraphQL"
status: proposed
skill: design-api
decided_at: "2026-11-16"
upstream: [ADR-011, ADR-012, ADR-013, "reports/before/ec-monolith/technology-stack.md", "reports/01_analysis/actors-roles-permissions.md", "reports/03_design/target-architecture.md#communication-patterns-per-edge"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-034", "OQ-003", "OQ-008", "reports/03_design/api-style-decisions.json", "reports/03_design/domain-event-catalog.json", "reports/03_design/scalardb-transaction.md"]
schema_version: 2
---

## Context

ADR-011 splits the monolith into order, inventory, payment, catalog and customer services behind a
gateway; ADR-012 runs checkout as ScalarDB shared-cluster global transactions in which inventory and
payment join as branches; ADR-013 makes checkout edges synchronous and reaction edges
outbox-relayed events. The legacy system is a Spring MVC REST backend with no presentation layer
(analyze-ui was skipped), so there is no UI and no third-party client with divergent projections.
The per-surface decision table is the canonical `reports/03_design/api-style-decisions.json`; this
record states the rationale at the surface level and does not restate it.

## Decision

We will expose every synchronous surface as REST (OpenAPI 3.1, Spring MVC): the public order,
catalog, customer and inventory surfaces through the gateway, and the internal checkout branch
commands (reserve / commit / release stock, charge / approve / decline / refund payment, checkout
snapshot) under `/internal/v1`, reachable only inside the cluster with a client-credentials token and
the global transaction id in `X-ScalarDB-Transaction-Id`. Ordering's two published events
(OrderPlaced, OrderConfirmed) are specified in AsyncAPI 3.0. No surface uses GraphQL or a hybrid, so
`/architect:design-graphql` does not run. The ScalarDB native GraphQL interface is not exposed.
Status `proposed` until OQ-034 is answered.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| GraphQL (Spring for GraphQL) for buyer reads, or a hybrid | No consumer needs different projections; reads are simple list/detail views where HTTP caching matters more than field selection; commands need explicit retry and status semantics. The database was not a factor |
| gRPC for the internal checkout branches | One caller (order-service), low volume and an all-Spring-MVC stack; protobuf tooling and a second error carrier add cost with no latency or streaming need |
| Events instead of synchronous branch calls | Checkout needs synchronous replies inside one global transaction (ADR-012, ADR-013) |
| Webhooks / synchronous calls for notification and loyalty | Reaction edges must never fail or slow checkout (BR-13, ADR-004) |

## Consequences

Easier: one framework, one Problem Details handler and one contract-test stack (OpenAPI request
validator with MockMvc) for all five services; the gateway can strangle legacy REST routes one by one.
Harder: internal branch endpoints must never be routed publicly (gateway rule, network policy). A
future storefront UI with divergent views would reopen the GraphQL question as a new surface
(design-api re-run). design-implementation and generate-api-code build on the five OpenAPI files;
generate-contract-tests uses their examples.
