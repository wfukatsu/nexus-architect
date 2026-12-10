---
id: ADR-003
title: "Ordering conforms to Identity: customer id from the authenticated principal, no object association"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/01_analysis/actors-roles-permissions.md"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-012", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

`Order.user` is a JPA `@ManyToOne` to `User`, and the acting user is taken from the request body instead of the principal (domain-analysis.md section 4.1, MD-04; SEC-06). The relationship was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-04) and is decided here.

## Decision

We will make BC-1 Ordering a Conformist to BC-5: it accepts the customer id that the authenticated principal carries and stores only that id on the order. There is no call and no object association. Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Anti-corruption layer in Ordering | The only thing crossing is an opaque id; a translation layer would add code without protecting anything |
| Customer-Supplier with a profile query | Ordering needs no profile data at checkout today; add a query only if a later requirement needs it |
| Keep the JPA association | Crosses a context boundary at the object level and blocks separate stores |

## Consequences

Easier: separate stores, and the fix for SEC-06 (buyer from the principal). Harder: order history views that need the buyer's name must join through an API or a read model. design-aggregate replaces `Order.user` with `CustomerId`; design-security defines the principal.
