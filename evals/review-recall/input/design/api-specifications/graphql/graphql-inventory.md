---
title: "GraphQL Operation Inventory - ec-monolith"
schema_version: 1
phase: "Phase 3: Design"
skill: design-api
eli5: false
generated_at: "2026-11-16T00:30:00Z"
input_files:
  - reports/03_design/api-style-decisions.json
---

# GraphQL Operation Inventory - ec-monolith

No surface in `reports/03_design/api-style-decisions.json` selects `graphql` or `hybrid`, so this
inventory is empty and `/architect:design-graphql` has nothing to design.

| Surface | Field coordinate | Kind | Backing operation |
|---------|------------------|------|-------------------|
| (none) | - | - | - |

Why GraphQL was rejected, per surface: see the `rejected_alternatives` of each surface in the
canonical JSON. In short, the system has no UI and no third-party client with divergent
projections, the reads are simple list and detail views where HTTP caching matters more than field
selection, and the commands need explicit retry and status semantics. ScalarDB was not a factor.
If a client with divergent views appears (for example, a storefront UI), design-api re-runs and
records a new surface.
