---
title: "Transformation Plan — ec-monolith to microservices"
schema_version: 1
phase: "Phase 3: Design"
skill: design-microservices
generated_at: "2026-11-15T22:40:00Z"
input_files:
  - reports/03_design/target-architecture.md
  - reports/03_design/bounded-contexts-redesign.md
  - reports/03_design/context-map.md
  - reports/02_evaluation/unified-improvement-plan.md
  - reports/02_evaluation/mmi-by-module.md
  - reports/before/ec-monolith/issues-and-debt.md
  - reports/before/ec-monolith/codebase-structure.md
  - work/context.md
---

# Transformation Plan — ec-monolith to microservices

## ELI5 — the short version

Think of it as renovating a shop while it stays open (an analogy). First we photograph how every
counter works today, so we notice if a change breaks something. Then we put up internal walls
inside the one building, and only after that do we move desks into their own rooms, the simplest
desks first. The checkout desk moves last, because it is the one customers depend on most.

**What it means for you**
- The shop never closes: every step keeps the current system running and can be undone.
- Each step starts only after the "photographs" (recorded tests of today's behaviour) still match.
- The product list and stock move out first; payment and checkout move once the payment-system
  licence question is settled.
- Points and e-mail services are built only if you confirm they are wanted.

**What you are asked to decide**
- OQ-027: allow recording today's behaviour as tests (needed before step 1).
- OQ-026: the ScalarDB licence and version, needed before step 6.
- OQ-001: whether the passwords committed to the code must be changed now (step 0).
- OQ-011: whether existing production data must be moved.

## Principles

- **Strangler fig.** An API gateway in front of the monolith routes one path family at a time to a
  new service; the monolith keeps serving everything not yet moved. Every step is reversible by
  routing back.
- **Modularize before extracting.** Boundaries are enforced in-process first (steps 1–4), so an
  extraction moves code that already talks through the future contract.
- **Characterization gate.** Every step names the legacy modules it touches and the
  `characterizationTest` suite (from `/architect:generate-characterization-tests`) that must pass on
  those modules **before the step starts and after it lands**. The suite does not exist yet — the
  repository has no tests (DEBT-05) — so every gate is `TBD (OQ-027)` until it has run. A step
  with no gate says why.
- **Order by independence.** MMI: catalog 64.0%, inventory 62.0%, payment 52.0%, user 52.0%,
  order 20.0% — extract the most independent first, the God service (`OrderService`) last.

Module names below are the legacy packages under `com.example.ec`.

## Roadmap

```mermaid
flowchart LR
    S0["0 Record behaviour + quick wins"] --> S1["1 Modularize inside monolith"]
    S1 --> S2["2 ScalarDB inside monolith"]
    S2 --> S3["3 Domain events + outbox"]
    S2 --> S4["4 Guarded lifecycle"]
    S3 --> S5["5 Extract catalog-service"]
    S4 --> S5
    S5 --> S6["6 Extract inventory-service"]
    S6 --> S7["7 Extract payment-service"]
    S7 --> S8["8 Extract order-service, identity provider, customer-service"]
    S3 --> S9["9 notification / loyalty services (OQ-003)"]
    S8 --> S10["10 Decommission monolith"]
```

## Steps

### Step 0 — Record current behaviour, then quick wins (plan items Q1–Q7)

| Item | Content |
|------|---------|
| 0a | Generate the characterization suite (`characterizationTest`) at the HTTP seam for every module (plan item Q3) — TBD (OQ-027) |
| 0b | Quick wins: secrets out of `AppConstants` / `application.properties` (SEC-03, OQ-001), parameterized product search (SEC-01), DTOs instead of entities (SEC-07), salted password hash (SEC-04), `Money` / `Quantity` value objects (Q5, currency TBD (OQ-007)), concurrency-safe reservation (DEBT-03) |
| Modules touched | `config`, `catalog`, `user`, `order`, `inventory`, `payment` |
| Characterization gate | 0a: **no gate** — it creates the gate (nothing to compare against yet). 0b: `characterizationTest` on `catalog`, `user`, `order`, `inventory`, `payment` — TBD (OQ-027); fixes of pinned defects (SEC-01, SEC-07) change their fixture under a recorded `@KnownDefect` decision |
| Exit | Suite green; no secrets in the repository; OQ-001 answered |
| Rollback | Revert commits; nothing deployed changes topology |

### Step 1 — Enforce boundaries inside the monolith (S1, S2, S5)

| Item | Content |
|------|---------|
| Change | Split `OrderService` into a checkout orchestrator plus calls through ports `InventoryPort`, `PaymentPort`, `CatalogQueryPort` (the future R-01 … R-03 contracts); `Order.user` → `customerId` (ADR-003); Payment writes its own record (ADR-001); Order aggregate owns status and total (AGG-001) |
| Modules touched | `order`, `inventory`, `payment`, `catalog`, `user` |
| Characterization gate | `characterizationTest` on `order`, `inventory`, `payment`, `catalog`, `user` — TBD (OQ-027) |
| Exit | No class in `order` references another module's repository or entity; suite green |
| Rollback | Revert; single deployable |

### Step 2 — Introduce ScalarDB inside the monolith

| Item | Content |
|------|---------|
| Change | Replace the JPA transaction with ScalarDB transactions on the same backing database, one namespace per future service (`ordering`, `inventory`, `payment`, `catalog`, `customer`); `placeOrder` becomes the two transactions TX-A / TX-B of ADR-012, still in one process (one-phase, no branches yet); failed payments and cancelled orders persist (OQ-013); data migration path per OQ-011 (seed-only is the recommended answer, which needs none) |
| Modules touched | `order`, `inventory`, `payment`, `catalog`, `user` (persistence layer) |
| Characterization gate | `characterizationTest` on `order`, `inventory`, `payment`, `catalog`, `user` — TBD (OQ-027); the decline scenario's fixture changes deliberately (rollback-and-lose → FAILED + CANCELLED persisted) once OQ-013 is answered |
| Exit | Suite green; no JPA cross-namespace joins; OCC conflict retry in place |
| Rollback | Feature flag back to the JPA repositories while the schema is dual-written |

### Step 3 — Domain events and transactional outbox (S4)

| Item | Content |
|------|---------|
| Change | Outbox table in `ordering`; `OrderPlaced` / `OrderConfirmed` written in TX-A / TX-B; relay to the broker (ADR-013); points and notification log stubs move to idempotent local handlers (OQ-003 decides whether they become real) |
| Modules touched | `order` |
| Characterization gate | `characterizationTest` on `order` — TBD (OQ-027) |
| Exit | Every confirmed order produces exactly one logical `OrderConfirmed`; duplicates ignored |
| Rollback | Disable relay; handlers revert to in-line stubs |

### Step 4 — Guarded order lifecycle (S6)

| Item | Content |
|------|---------|
| Change | Transitions guarded by the Order aggregate (BR-18); ship / deliver commands per OQ-006 (ADR-005) |
| Modules touched | `order` |
| Characterization gate | `characterizationTest` on `order` — TBD (OQ-027); unguarded transitions pinned today become `@KnownDefect` changes |
| Exit | Illegal transitions rejected; suite green |
| Rollback | Revert |

### Step 5 — Extract `catalog-service` (S7)

| Item | Content |
|------|---------|
| Change | Deploy API gateway in front of the monolith; move `/api/products/**` to `catalog-service` with namespace `catalog`; monolith's `CatalogQueryPort` becomes an HTTP client (R-01); `ProductRegistered` via outbox to Inventory once OQ-021 settles (until then stock records are opened by the admin command) |
| Modules touched | `catalog`, `order` (port adapter) |
| Characterization gate | `characterizationTest` on `catalog` and `order` — TBD (OQ-027), run against the gateway URL |
| Exit | Gateway routes products to the new service; monolith no longer reads `products` |
| Rollback | Route back to the monolith; namespace untouched |

### Step 6 — Extract `inventory-service` (S7)

| Item | Content |
|------|---------|
| Prerequisite | OQ-026 answered (ScalarDB Cluster 3.19+); otherwise switch ADR-012 to the Saga fallback first |
| Change | Deploy the one shared ScalarDB Cluster; move `inventory` to `inventory-service`; monolith runs TX-A / TX-B as global transactions with inventory as a branch (Microservice Transaction API, shared cluster) |
| Modules touched | `inventory`, `order` (port adapter, transaction code) |
| Characterization gate | `characterizationTest` on `inventory` and `order` — TBD (OQ-027), including concurrent-reservation scenarios |
| Exit | No overselling under concurrent checkout; suite green |
| Rollback | Route back; namespace shared, no data move |

### Step 7 — Extract `payment-service` (S8)

| Item | Content |
|------|---------|
| Change | Move `payment` to `payment-service` with the provider ACL and the reconciler (T4); payment becomes a branch in TX-A / TX-B |
| Modules touched | `payment`, `order` |
| Characterization gate | `characterizationTest` on `payment` and `order` — TBD (OQ-027); the `4242` test-double rule (BR-11) stays a fixture of the adapter's stub |
| Exit | Crash between charge and settle recovered by the reconciler in a test; suite green |
| Rollback | Route back |

### Step 8 — Extract `order-service`; identity provider and `customer-service` (S8)

| Item | Content |
|------|---------|
| Change | The remaining monolith core becomes `order-service`; accounts move to the identity provider (JWT with customer id and role), profiles to `customer-service` (naming TBD (OQ-004)); `SecurityConfig` replaced by gateway + resource-server checks (ROLE_ADMIN, SEC-02) |
| Modules touched | `order`, `user`, `config` |
| Characterization gate | `characterizationTest` on `order` and `user` — TBD (OQ-027); authentication fixtures re-recorded against the identity provider's token flow under a recorded decision (the seam itself changes) |
| Exit | Monolith serves no route |
| Rollback | Route back; identity provider runs in parallel with the legacy login until cut-over |

### Step 9 — `notification-service` and `loyalty-service` (conditional, OQ-003)

| Item | Content |
|------|---------|
| Change | New services consuming `OrderPlaced` / `OrderConfirmed`; mail ACL |
| Modules touched | none in the legacy code beyond removing the handlers from `order` |
| Characterization gate | **No gate for the new services** — the legacy behaviour is a log line with no observable output to pin; `characterizationTest` on `order` — TBD (OQ-027) — guards the handler removal |
| Exit | Points awarded once per order; notification failure never fails checkout |
| Rollback | Re-enable the local handlers |

### Step 10 — Decommission the monolith

| Item | Content |
|------|---------|
| Change | Remove the monolith deployable and its JPA schema |
| Modules touched | all (deletion) |
| Characterization gate | Full `characterizationTest` suite against the gateway — TBD (OQ-027) — final run; after this step the suite is retired in favour of each service's contract tests |
| Exit | No traffic to the monolith for an agreed period |
| Rollback | Not after deletion — keep the last image for one release cycle |

## Step-to-decision map

| Step | Plan items | Decisions / questions gating it |
|------|------------|----------------------------------|
| 0 | Q1–Q7 | OQ-001, OQ-027, OQ-007 |
| 1 | S1, S2, S5 | ADR-001, ADR-003, ADR-006, ADR-007 |
| 2 | S3 (part) | ADR-012, OQ-013, OQ-011 |
| 3 | S4 | ADR-004, ADR-013, OQ-003 |
| 4 | S6 | ADR-005, OQ-006 |
| 5 | S7 | ADR-007, ADR-011, OQ-021 |
| 6 | S7 | ADR-012, OQ-026, OQ-002 |
| 7 | S8 | ADR-009, ADR-012 |
| 8 | S8 | ADR-002, ADR-003, OQ-004 |
| 9 | S4 | ADR-004, OQ-003 |
| 10 | — | — |

## Open questions

| ID | Question | Status | Affects |
|----|----------|--------|---------|
| OQ-027 | Run characterization-test generation, and at which seam | unasked | Every gate |
| OQ-026 | ScalarDB edition / version | unasked | Steps 6–8 |
| OQ-001 | Rotate committed credentials | unasked | Step 0 |
| OQ-011 | Production data to migrate | unasked | Step 2 |
| OQ-013 | Persist failed payments / cancelled orders | unasked | Step 2 |
| OQ-003 | Notification / Loyalty in scope | unasked | Steps 3, 9 |
| OQ-006 | Shipping in scope | unasked | Step 4 |
| OQ-021 | Product as an aggregate | unasked | Step 5 |
| OQ-004 | Customer / Account naming | unasked | Step 8 |
