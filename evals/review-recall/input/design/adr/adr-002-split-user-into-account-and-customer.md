---
id: ADR-002
title: "Split User into Account (login identity) and Customer (buyer profile)"
status: proposed
skill: redesign
decided_at: "2026-11-16"
upstream: ["reports/01_analysis/ubiquitous-language.md#synonyms-one-concept-several-names", "reports/03_design/domain-analysis.md#subdomain-classification"]
supersedes: []
deciders: ["architect", "domain expert"]
evidence: ["OQ-004", "reports/03_design/bounded-contexts-redesign.md"]
schema_version: 2
---

## Context

The `User` entity serves both as the login identity (e-mail, password hash, role) and as the buyer (name, owner of orders); the code, the role name and the API labels use different words for it (ubiquitous-language.md S-01). domain-analysis.md section 1.1 recommends splitting the buyer profile from the generic identity. Changing the meaning of `User` is a boundary change inside BC-5.

## Decision

We will model BC-5 Identity & Customer with two separate concepts: Account (login identity, credentials, role; generic, ideally a standard identity provider) and Customer (the buyer profile referenced by other contexts by id). Status is `proposed`; the answer to OQ-004 ("Customer" for the buyer and "Account" for the login, or "User" everywhere) promotes or replaces it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Keep `User` for both (today's code) | Keeps the role/entity mismatch and the S-01 synonym; ties buyer data to the identity provider choice |
| Make Customer a separate bounded context now | No customer-specific behaviour exists yet (no addresses, no preferences); a second context would be empty. Revisit if OQ-006 adds shipping addresses |
| Rename to Customer everywhere | Would also rename the administrator's record, which is not a buyer |

## Consequences

Easier: identity can move to a standard provider without touching buyer data; other contexts hold only `CustomerId`. Harder: one more aggregate in BC-5. design-aggregate defines Account and Customer; design-security uses Account for authentication.
