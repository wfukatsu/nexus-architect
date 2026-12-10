---
id: ADR-004
title: "Loyalty and Notification become separate contexts fed by Ordering's published events"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural", "reports/before/ec-monolith/issues-and-debt.md"]
supersedes: []
deciders: ["architect", "product owner"]
evidence: ["OQ-003", "OQ-007", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

Points (BR-12) and notifications (BR-13) exist only as log statements inside `OrderService` (DEBT-11). Plan item S4 moves them to event handlers. domain-analysis.md section 4.3 (R-06, R-07, R-10) proposed them as Published Language consumers; this record decides the boundary.

## Decision

We will extract BC-6 Notification and BC-7 Loyalty from Ordering. Ordering publishes `OrderPlaced` and `OrderConfirmed` as a published language; both contexts consume them, and Notification reaches the mail server through an anti-corruption layer. A delivery or points failure never fails an order. Status is `proposed`; the answer to OQ-003 promotes it (in scope), or replaces it with dropping the stubs (out of scope).

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Keep them inside Ordering as synchronous calls | Keeps the God service (DEBT-01) and lets a mail failure fail checkout |
| Ordering calls each context synchronously (Customer-Supplier) | Ordering would depend on every new downstream consumer; events invert that dependency |
| Drop the stubs entirely | Valid only if OQ-003 answers out of scope |

## Consequences

Easier: Ordering shrinks; new consumers need no change to Ordering. Harder: event delivery must be reliable (an outbox or equivalent), decided by design-microservices. design-aggregate defines the events in the Domain Event Catalog.
