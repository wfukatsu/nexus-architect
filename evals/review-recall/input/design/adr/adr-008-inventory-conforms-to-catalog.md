---
id: ADR-008
title: "Inventory conforms to Catalog's product id and creates a stock record on product registration"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-005", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

`Inventory.productId` references the product by id only, and stock records are created by the seeder (`DataLoader`), not by registration. The pattern was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-05) and is decided here.

## Decision

We will make BC-2 Inventory a Conformist to BC-3 Catalog: it adopts Catalog's product id unchanged and creates an empty stock record when it receives `ProductRegistered`. Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Customer-Supplier with Inventory-specific product data | Inventory needs only the id; nothing to negotiate |
| Anti-corruption layer | Nothing to translate; the id is stable |
| Create stock records on first stock maintenance | Leaves registered products without a stock record, so checkout must handle a missing record |

## Consequences

Easier: every sellable product has a stock record. Harder: registration and stock creation are eventually consistent. design-aggregate defines the creation rule.
