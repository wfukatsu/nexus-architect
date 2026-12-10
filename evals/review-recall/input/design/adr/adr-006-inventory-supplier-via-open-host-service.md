---
id: ADR-006
title: "Inventory is a supplier to Ordering through published reserve, commit and release commands"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/02_evaluation/unified-improvement-plan.md#short-term-quick-wins-before-any-split", "reports/before/ec-monolith/issues-and-debt.md", "reports/01_analysis/ubiquitous-language.md#homonyms-one-name-several-concepts"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-002", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

Ordering reads `InventoryRepository` directly and calls `InventoryService.reserve` / `confirm`; the stock check is duplicated (DEBT-12), not race-safe (DEBT-03), and release is never called (DEBT-02). "confirm" means two things (S-04). The pattern was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-02) and is decided here.

## Decision

We will make BC-2 Inventory the only writer of stock, exposed as an open host service with the commands `ReserveStock`, `CommitReservation` (replacing "confirm") and `ReleaseReservation` and the query `GetAvailability`, in a Customer-Supplier relationship where Ordering is the customer. Ordering no longer reads the stock table. Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Shared database (today) | Keeps the race and blocks separate stores |
| Conformist: Ordering adopts Inventory's internal model | Ordering would depend on stock internals (on-hand, reserved) it does not need |
| Event-only (Ordering publishes, Inventory reacts) | Reservation must answer before charging (BR-09); a pure event flow cannot reject a checkout synchronously |

## Consequences

Easier: one place for BR-04 / BR-17 and concurrency control; Inventory extractable first (S7). Harder: the reserve-charge-commit sequence spans contexts (OQ-002). design-aggregate models the stock record; design-scalardb decides the transaction boundary.
