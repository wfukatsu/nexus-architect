---
id: ADR-001
title: "Payment context owns the payment record; Ordering is its customer via an open host service"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#microservice-boundary-classification", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural", "reports/before/ec-monolith/issues-and-debt.md"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-013", "OQ-002", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

Today `OrderService.placeOrder` calls `PaymentGateway.charge` and writes the `payments` table through `PaymentRepository` (domain-analysis.md section 4.1, finding MD-02; DEBT-01, DEBT-04). The `payment` package therefore has no owner of its own data. The pattern was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-03) and is decided here. Plan items S1, S5 and S8 depend on it.

## Decision

We will make BC-4 Payment the only writer of the payment record and the only caller of the payment service provider. BC-1 Ordering becomes its customer in a Customer-Supplier relationship and calls the published commands `ChargePayment` (idempotent per order id), `RefundPayment` and the query `GetPaymentForOrder`. Ordering reacts to the result by changing the order status. Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Keep Ordering writing `payments` (status quo) | Leaves Payment without data ownership; blocks extracting Payment (S8) and keeps the shared-database coupling |
| Fold payment into Ordering as one context | Mixes a generic, provider-facing capability with the core model; card-data compliance would spread into Ordering |
| Conformist: Ordering conforms to the provider API directly | Couples the core to an external vendor's model; replacing the provider would rewrite Ordering |

## Consequences

Easier: Payment can record failed attempts (OQ-013) and be extracted on its own. Harder: checkout now spans two contexts, so the consistency mechanism (OQ-002) must be decided by design-microservices and design-scalardb. design-aggregate models the Payment aggregate; design-api specifies the commands.
