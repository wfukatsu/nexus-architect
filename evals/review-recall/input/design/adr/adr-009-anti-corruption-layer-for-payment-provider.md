---
id: ADR-009
title: "An anti-corruption layer separates Payment from the payment service provider"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/03_design/domain-analysis.md#relationship-table", "reports/02_evaluation/unified-improvement-plan.md#medium-to-long-term-structural"]
supersedes: []
deciders: ["architect"]
evidence: ["OQ-015", "OQ-001", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

`PaymentGateway` is an in-process mock (cards starting `4242` approved, BR-11) with the API key in code (SEC-03). Plan item S5 asks for a domain-owned `PaymentPort` with adapters and Fakes. The pattern was first proposed in `reports/03_design/domain-analysis.md` section 4.3 (R-09) and is decided here.

## Decision

We will put an anti-corruption layer between BC-4 Payment and the provider: Payment defines its own `PaymentPort` in its language (charge, refund, result), and a provider adapter translates. The mock becomes a test Fake. Status is `proposed` because this was a non-interactive run and no one approved it; the answer to OQ-015 (architect review of the redesign decisions) promotes it to `accepted`.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Conformist to the provider's API | Provider vocabulary and error model would leak into Payment; switching provider rewrites Payment |
| Keep the mock in production code | Test-double behaviour (BR-11) is not a business rule |

## Consequences

Easier: provider swap, offline tests with a Fake. Harder: an adapter to maintain per provider. design-security moves the credentials to a secret store; generate-scalardb-code generates the port and Fake.
