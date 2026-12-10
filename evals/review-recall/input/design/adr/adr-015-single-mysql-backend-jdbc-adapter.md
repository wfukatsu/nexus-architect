---
id: ADR-015
title: "All ScalarDB-managed namespaces on one MySQL 8 database through the JDBC adapter"
status: proposed
skill: design-scalardb
decided_at: "2026-11-16"
upstream: [ADR-011, ADR-012, "reports/before/ec-monolith/technology-stack.md", "reports/01_analysis/data-model-analysis.md#implications-for-the-target-design"]
supersedes: []
deciders: ["architect"]
evidence: [OQ-035, OQ-036, OQ-011, "README.md"]
schema_version: 2
---

## Context

Six ScalarDB namespaces are designed: `ordering`, `inventory`, `payment`, `catalog`, `customer` and `loyalty` (conditional on OQ-003). The legacy system runs on MySQL 8.0 (`docker-compose.yml`, `technology-stack.md`), and the team operates it today. No requirement asks for a wide-column store's write scale or for physical isolation per service. Volume targets are unknown (OQ-036). The repository README sketches a polyglot target with MySQL for orders, Cassandra for inventory and PostgreSQL for payments, joined by ScalarDB. That sketch is a sample expectation, not a stated requirement. ScalarDB 3.20 supports MySQL 8.0 and 8.4 (`products/scalardb/3.20/requirements.md`).

## Decision

We will back **every** ScalarDB-managed namespace with **one MySQL 8 database product through ScalarDB's JDBC adapter**. Each namespace becomes its own MySQL schema, and the Consensus Commit coordinator table lives in the same server. No ScalarDB-managed table uses a MySQL-specific feature (no triggers, CHECK constraints, foreign keys or native ENUMs), so a later backend change stays a ScalarDB configuration change plus a data copy. The product is the only thing decided here. The MySQL version, the HA topology and any managed service (for example Amazon RDS or Aurora MySQL) belong to design-infrastructure. Status `proposed`: OQ-035 promotes it.

## Alternatives considered

| Alternative | Why rejected |
|-------------|--------------|
| Polyglot through multi-storage: MySQL (orders), Cassandra (inventory), PostgreSQL (payments), as in the README sketch | Three products to operate, back up and restore consistently. Consensus Commit across three stores needs a coordinated backup. Cassandra rules out JDBC-only cross-partition scan ordering and makes the hot StockRecord row's OCC slower (lightweight transactions). No requirement asks for any of this. Revisit only if OQ-036 shows inventory write volume beyond one RDBMS |
| One PostgreSQL server | Technically equivalent for this design. It adds a product switch without a benefit, since the team runs MySQL today |
| Leave catalog, customer and loyalty outside ScalarDB, on plain JPA | It would contradict target-architecture.md and transformation-plan step 2, which put them in ScalarDB namespaces. One data-access model and one backup scope are simpler. None of these namespaces joins a global transaction, so the cost is only the metadata columns |
| Cloud NoSQL (DynamoDB, Cosmos DB) | No cloud has been chosen yet. Cosmos DB limits BIGINT to ±2^53 |

## Consequences

Easier: one backup scope and one restore point for all ScalarDB data; per-namespace schemas keep ownership visible; JDBC lets cross-partition scans be ordered and filtered for catalog listing. Harder: one database is a shared failure domain for all services, and design-infrastructure and design-disaster-recovery must size and replicate it. Data isolation between services rests on ScalarDB namespace permissions and service credentials, not on separate servers (design-security). If OQ-035 picks the polyglot option, scalardb-schema.md is unchanged except for the `scalar.db.multi_storage.*` namespace mapping, and this record is superseded.
