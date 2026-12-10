---
id: ADR-011
title: "Split the monolith into five deployable services plus two conditional ones, one service per bounded context"
status: proposed
skill: design-microservices
decided_at: "2026-11-16"
upstream: [ADR-001, ADR-002, ADR-004, ADR-005, ADR-007, ADR-009, "reports/03_design/bounded-contexts-redesign.md#context-overview", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural", "reports/02_evaluation/mmi-by-module.md"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-003", "OQ-006", "OQ-009", "OQ-025", "reports/03_design/context-map.md", "reports/01_analysis/domain-code-mapping.md"]
schema_version: 2
---

## Context

`redesign` drew eight bounded contexts (BC-1 … BC-8), two of them conditional on OQ-003 and one deferred by ADR-005. The legacy code has five business packages (`com.example.ec.order`, `inventory`, `catalog`, `payment`, `user`) and a `config` package; MMI scores Catalog (64.0%) and Inventory (62.0%) as the most independent, `order` (20.0%) as the least. This record decides how many deployable services the target has and how contexts map to them — the granularity every later design skill (design-scalardb, design-api, design-infrastructure) builds on.

## Decision

We will deploy one service per confirmed bounded context: `order-service` (BC-1, including the ship / deliver transitions while BC-8 stays folded per ADR-005), `inventory-service` (BC-2), `catalog-service` (BC-3), `payment-service` (BC-4, with the payment-provider anti-corruption layer as an in-process adapter per ADR-009), and `customer-service` (BC-5 customer profile) behind a standard identity provider that owns accounts, credentials and roles (BC-5 identity, ADR-002). `notification-service` (BC-6) and `loyalty-service` (BC-7) are deployed only if OQ-003 answers "in scope"; until then the log stubs stay as local event handlers inside `order-service` (transformation-plan step 3) and no separate deployable exists. Fulfilment gets no service until OQ-006. An API gateway fronts all services. Status is `proposed`; OQ-025 (architect approval of this phase's records) promotes it, and OQ-003 / OQ-006 change only the conditional rows.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Modular monolith only (enforce boundaries, one deployable) | Satisfies plan items S1–S6 but not S7–S8; kept as the intermediate state of the transformation plan, not the target |
| Three coarse services (commerce = Ordering + Inventory + Payment, Catalog, Identity) | Avoids distributed checkout transactions, but keeps Payment's PCI-scoped adapter and stock arithmetic inside the core and keeps the God-service coupling (DEBT-01, DEBT-04) one deployable wide |
| Finer split (separate reservation service, separate payment-gateway adapter service, separate order-query service) | No team, load or isolation requirement justifies them; each adds a network hop inside checkout |
| Fulfilment as its own service now | Its scope and actor are unknown (OQ-006); ADR-005 folds it into Ordering |
| Build the account store in-house as `identity-service` | Authentication and roles are a generic subdomain; a standard identity provider removes SEC-02 / SEC-04 risk |

## Consequences

Easier: each service owns one ScalarDB namespace (or its own store for the identity provider), can be released alone, and the extraction order follows MMI (Catalog, Inventory, Payment, Order). Harder: checkout spans three services and needs the cross-service transaction mechanism of ADR-012; events need the delivery mechanism of ADR-013. design-scalardb designs one namespace per service; design-api writes one contract per service plus the AsyncAPI channels; design-infrastructure deploys five (to seven) services, the gateway and the identity provider.
