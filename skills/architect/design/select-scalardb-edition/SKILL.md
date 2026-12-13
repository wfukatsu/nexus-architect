---
description: |
  Choose the ScalarDB edition (Community, Enterprise Standard or Premium, plus Enterprise Options),
  deployment mode and cluster topology through a short interview.
model: sonnet
---

# ScalarDB Edition Selection

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Select the optimal ScalarDB edition, deployment mode, and — when the system is microservices — the
cluster topology and cross-service transaction mechanism, based on project requirements.

## Decision Criteria

Use AskUserQuestion to confirm the following step by step:
1. Need for multi-DB distributed transactions
2. Whether an SQL / JDBC / Spring Data JDBC interface is required (**Enterprise Premium**,
   not Standard — this is the most common mis-scoping). GraphQL does not move the edition: this
   toolkit's GraphQL API is the Spring for GraphQL application API, not a ScalarDB interface
3. Whether analytical queries are required, and on which ScalarDB Analytics edition: Community
   (Apache-2.0, 3.20+) or the **Enterprise Option**, which is contracted separately and not included in
   Premium (@rules/scalardb/scalardb-edition-profiles.md)
4. Whether encryption at rest / wire encryption, or attribute-based access control, is required
   (Premium; ABAC is an **Enterprise Premium Option** and in Public Preview)
5. Whether transactions must span microservices, and if so which mechanism — shared cluster
   (one-phase), the Microservice Transaction API with a Transaction Coordinator (3.19+; the
   application-driven 2PC interface is deprecated as of 3.19 and removed in 3.20), or ScalarDB Saga (3.20 GA,
   Apache-2.0, no edition gate) for eventual consistency. See @rules/scalardb/scalardb-cross-service-transactions.md
6. **Who else must reach the data with SQL** — psql / PostgreSQL drivers / BI tools point to the
   PostgreSQL wire protocol (Cluster 3.20+, Enterprise, tier to confirm; or the Apache-2.0
   standalone frontend on a trusted network), and a legacy SQL application that must keep its
   native SQL on one database shared with ScalarDB points to ScalarDB Native JDBC (Apache-2.0, any
   edition). Neither substitutes for the Premium SQL interface in a Java application; neither
   requires it either. See @rules/scalardb/scalardb-postgres-frontend-patterns.md and
   @rules/scalardb/scalardb-native-jdbc-patterns.md
7. Support level requirements — SLA figures come from the commercial contract, not the edition name;
   do not state one that has not been confirmed

Also pin the **version line** as part of the selection: read which lines are supported, and when each
one's maintenance ends, from `products/scalardb/index.md` in the bundle at the time of the decision.

Edition comparison, feature matrix, version support windows: @rules/scalardb/scalardb-edition-profiles.md
Cross-service mechanism selection: @rules/scalardb/scalardb-cross-service-transactions.md, @rules/scalardb/scalardb-saga-patterns.md
Version-pinned feature/edition facts: @rules/knowledge/okf-knowledge-bundle.md — verify each edition-gated
feature against the pinned release's concepts (frontmatter `editions` / `feature_status`) before
recommending it, and flag Public and Private Preview features explicitly.

## Progress Registry

Before the first step, record `select-scalardb-edition` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Output

| File | Content |
|------|---------|
| `reports/03_design/scalardb-edition-selection.md` | Selection result and rationale — edition, version line, deployment mode, cluster topology, and any separately contracted Option add-ons |

Output language and frontmatter: @rules/reports/output-conventions.md. A cluster topology drawn as a
diagram shows each Scalar product with its icon (@rules/reports/scalar-product-icons.md).

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-scalardb | Output destination (uses edition information as input) |
