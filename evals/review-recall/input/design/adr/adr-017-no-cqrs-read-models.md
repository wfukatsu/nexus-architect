---
id: ADR-017
title: "No CQRS: every aggregate is read from its write tables; read models are adopted only on named triggers"
status: proposed
skill: design-scalardb
decided_at: "2026-11-16"
upstream: [AGG-001, AGG-002, AGG-003, "reports/01_analysis/data-model-analysis.md#index-analysis"]
supersedes: []
deciders: ["architect"]
evidence: [OQ-036, OQ-021]
schema_version: 2
---

## Context

The skill requires a per-aggregate decision on read models and CQRS. No NFR document exists on this legacy path: neither `reports/04_quality/nfr.md` nor `requirements-definition.md` is present. The queries in the legacy code are order history per customer, order detail, payment by order, availability per product, and product listing and search (seed volume of 10 products). No reporting consumer is named. The decision is therefore taken from the access paths and the contention evidence, and it is marked `assumed` until OQ-036 gives the targets.

## Decision

We will **not** adopt CQRS or separate read models for AGG-001 Order, AGG-002 StockRecord or AGG-003 Payment. Each query reads the aggregate's own tables, or an index table written in the same transaction (`customer_orders`), which is part of the write model and not a projection. Product search reads `catalog.products` through a filtered cross-partition scan. A read model is adopted later only on one of three triggers, each measured against OQ-036:

1. availability reads on a hot product make checkout transactions retry: StockRecord gets an eventually consistent availability projection;
2. product count or search latency exceeds the target: catalog gets a search index fed by its outbox;
3. a reporting consumer appears: it reads ScalarDB Analytics (a separately contracted Enterprise Option), not the transactional tables.

Status `proposed`: OQ-036 and OQ-038 promote it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| CQRS for Order (order-history projection fed by events) | `customer_orders` already serves history in one partition read. A projection would add lag (a buyer would not see a just-placed order) and a rebuild procedure, for no measured need |
| Availability read model for StockRecord now | Hot-product read traffic is not measured. A projection shows stale availability and still needs the transactional check at reserve time. Held as trigger 1 |
| Search index (for example OpenSearch) for catalog now | Ten products. A filtered scan is enough until trigger 2 |
| ScalarDB Analytics for reporting now | No reporting consumer, and it is an extra contract |

## Consequences

There is no projection lag, no rebuild procedure and no extra storage. Every read is consistent with the last commit. The cost is that read traffic hits the transactional tables: a read of a record being committed can conflict, and the reader retries. design-observability tracks conflict and retry rates per table, which are the evidence for the triggers above. review-scalardb reads the decision table in scalardb-schema.md.
