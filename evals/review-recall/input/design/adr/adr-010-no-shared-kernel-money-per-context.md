---
id: ADR-010
title: "No Shared Kernel between business contexts; Money is part of each context's published language"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/02_evaluation/unified-improvement-plan.md#short-term-quick-wins-before-any-split"]
supersedes: []
deciders: ["architect", "product owner"]
evidence: ["OQ-007", "OQ-015", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

Today all contexts share one schema and Java classes (a shared kernel by accident). Plan item Q5 introduces a `Money` value object; domain-analysis.md section 4.3 names Money as the only Shared Kernel candidate, with a shape that depends on the currency (OQ-007).

## Decision

We will not use a Shared Kernel between business contexts. Money (amount, and currency TBD (OQ-007)) is defined in each context's published language and each context keeps its own value type. Status is `proposed`; the answers to OQ-007 (currency) and OQ-015 (review) promote it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Shared Kernel library with `Money` | Couples the release cycles of all contexts to one library for a small type; reasonable only if multi-currency logic grows |
| Shared database schema (today) | Blocks separate stores and independent change |

## Consequences

Easier: contexts change and deploy independently. Harder: the Money type is duplicated and must stay compatible on the wire. design-api fixes the wire format; design-aggregate defines each value type.
