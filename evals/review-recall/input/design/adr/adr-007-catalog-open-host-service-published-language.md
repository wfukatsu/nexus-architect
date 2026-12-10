---
id: ADR-007
title: "Catalog serves Ordering through an open host service with a published product language"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-007", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

Ordering reads `ProductRepository.findById` for name and price and accepts inactive products (BR-03 gap). Catalog is read by many and written by few (domain-analysis.md section 2.1, blackboard). The pattern was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-01) and is decided here.

## Decision

We will expose BC-3 Catalog as an open host service with a published language for products (id, name, current price, active). Ordering queries it at checkout, rejects inactive products and copies a price snapshot into the order line (BR-06). Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Ordering reads the products table (today) | Shared-database coupling; blocks extracting Catalog first |
| Replicate the catalog into Ordering by events | Adds a local copy and staleness for a simple lookup; reconsider only if query latency demands it |
| Customer-Supplier tailored to Ordering | Catalog has several consumers (browse, search, checkout); one general published contract serves all |

## Consequences

Easier: Catalog can be extracted first (S7) and serve browsing and checkout alike. Harder: checkout depends on Catalog's availability at order time. design-api specifies the query.
