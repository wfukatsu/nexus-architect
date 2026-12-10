---
id: ADR-014
title: "ScalarDB Cluster, Enterprise Standard, version 3.20, one shared cluster, CRUD API only"
status: proposed
skill: design-scalardb
decided_at: "2026-11-16"
upstream: [ADR-011, ADR-012, "reports/before/ec-monolith/technology-stack.md", "reports/03_design/target-architecture.md#cross-service-transactions-and-their-mechanism"]
supersedes: []
deciders: ["architect"]
evidence: [OQ-026, OQ-036, OQ-038]
schema_version: 2
---

## Context

ADR-012 (design-microservices) runs checkout as two global transactions on the ScalarDB Microservice Transaction API in the shared-cluster pattern. That API is handed out only by ScalarDB Cluster: Core's `TransactionFactory.getGlobalTransactionManager()` throws `UnsupportedOperationException` on the Community edition. The legacy code base has no ScalarDB dependency (`build.gradle` lists Spring Data JPA and the MySQL driver only), so there is no existing pin to read. The edition and version question is open as OQ-026 (unasked), and selecting a licensed edition is never a routine version choice, so the pin cannot be confirmed in this non-interactive run. Grounding: OKF bundle v1.3.0, `products/scalardb/3.20/` (`scalardb-cluster/deployment-patterns-for-microservices.md`, `scalardb-cluster/api-guide.md`, `releases/release-notes.md`). ScalarDB 3.20 is the newest line whose `maintenance` is `supported`.

## Decision

We will design on **ScalarDB Cluster 3.20 (Enterprise Standard)**, deployed as **one shared cluster** that every service reaches (`scalar.db.transaction_manager=cluster`, `scalar.db.cluster.client.transaction_coordinator.enabled=false`). Services use the **Java CRUD API only** (`GlobalTransactionManager` / `BranchTransaction` for checkout, `DistributedTransactionManager` for single-service transactions). No SQL, JDBC, GraphQL or PostgreSQL wire-protocol access is designed, so Enterprise Premium is not needed. The data model uses no 3.20-only feature, so 3.19 Cluster would run the same CRUD design. Status `proposed`: OQ-026 promotes it. The approval of this phase's records is OQ-038.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Enterprise Premium (SQL / JDBC / GraphQL interfaces) | No consumer needs SQL. Product search runs on a filtered cross-partition scan in the CRUD API. Choose Premium only if a BI tool or a SQL client must read ScalarDB-managed tables (OQ-036) |
| Community (Core library) 3.20 | It hands out no `GlobalTransactionManager`, so ADR-012 cannot run. Checkout would fall back to ScalarDB Saga with compensations. This remains ADR-012's documented fallback if OQ-026 answers "Community" |
| ScalarDB Cluster 3.19 | Same CRUD design. It is one minor older, and its guide pages predate the Microservice Transaction API documentation. Acceptable if 3.20 cannot be licensed |
| Separated clusters with a Transaction Coordinator | Rejected by ADR-012, because there is no resource-isolation or per-team requirement. Moving to it later is a configuration-only change |

## Consequences

generate-scalardb-code depends on `com.scalar-labs:scalardb-cluster-java-client-sdk` at the 3.20 patch the bundle names (3.20.0), confirmed through `work/version-decisions.json` once OQ-026 is answered. That file is not written by this run, because the edition is licensed and needs explicit confirmation. Step 2 of the transformation plan (ScalarDB inside the monolith, one process) can run on Core alone, but from step 6 onward Cluster is a prerequisite. estimate-cost prices Cluster per node. If OQ-036 reveals a SQL/BI consumer, this record is superseded by a Premium record.
