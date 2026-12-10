---
id: ADR-005
title: "Fulfilment stays inside Ordering as lifecycle transitions until shipping scope is decided"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#microservice-boundary-classification", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural"]
supersedes: []
deciders: ["architect", "product owner"]
evidence: ["OQ-006", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

`OrderStatus.SHIPPED` and `DELIVERED` exist but no code, actor or data sets them (BR-18, DEBT-08). domain-analysis.md section 3 lists Fulfilment as a conditional Process context (R-08). A separate context would introduce a boundary the code does not have.

## Decision

We will not create BC-8 Fulfilment as a separate context for now; the ship and deliver transitions stay in BC-1 Ordering's guarded lifecycle. If OQ-006 answers that a separate fulfilment role or an external system performs shipping, BC-8 becomes a downstream Customer-Supplier context fed by `OrderConfirmed` and reporting `OrderShipped` / `OrderDelivered`; if it answers out of scope, the two states are removed. Status is `proposed`; the answer to OQ-006 promotes or supersedes it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Create Fulfilment as a separate context now | No actor, endpoint or data exists; the context would be speculative |
| Drop SHIPPED and DELIVERED now | Pre-empts OQ-006, which may put shipping in scope |

## Consequences

Easier: no premature context. Harder: if shipping grows, the transitions move out of Ordering later. design-state-machine models the lifecycle with the OQ-006 branch.
