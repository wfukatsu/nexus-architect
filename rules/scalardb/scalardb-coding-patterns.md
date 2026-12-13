# ScalarDB Coding Patterns

This file is a consolidated index for ScalarDB coding patterns. Each topic is covered in detail by its dedicated rule file.

## Rule Files

| Topic | File | When to Read |
|-------|------|--------------|
| Version-pinned official docs (ScalarDB/ScalarDL, per product/version/edition) | @rules/knowledge/okf-knowledge-bundle.md | **First**, before any ScalarDB/ScalarDL design or implementation decision — pins the docs to the project's actual release |
| CRUD API operations (Get, Scan, Insert, Upsert, Update, Delete) | @rules/scalardb/scalardb-crud-patterns.md | Writing CRUD operations |
| JDBC/SQL operations (SELECT, INSERT, JOIN, aggregates) | @rules/scalardb/scalardb-jdbc-patterns.md | Writing SQL-based operations |
| Exception handling and retry logic | @rules/scalardb/scalardb-exception-handling.md | Catching and handling exceptions |
| A transaction that spans services (shared cluster, Microservice Transaction API, Saga) | @rules/scalardb/scalardb-cross-service-transactions.md | Choosing or writing a cross-service transaction |
| Application-driven two-phase commit (ScalarDB ≤ 3.19 only, removed in 3.20) | @rules/scalardb/scalardb-2pc-legacy.md | Reading or maintaining such code on a release up to 3.19 |
| ScalarDB Saga (sagas and TCC with compensations) | @rules/scalardb/scalardb-saga-patterns.md | A cross-service flow that cannot be one ACID transaction |
| Native SQL beside ScalarDB on the same tables | @rules/scalardb/scalardb-native-jdbc-patterns.md | A SQL application keeping its native SQL |
| PostgreSQL wire protocol (psql, PostgreSQL drivers, Spring Data / MyBatis inside one service) | @rules/scalardb/scalardb-postgres-frontend-patterns.md | Service-local SQL or BI over ScalarDB data |
| Edition, deployment mode and version line | @rules/scalardb/scalardb-edition-profiles.md | Selecting or checking the edition |
| Users, roles, privileges and attribute-based access control | @rules/scalardb/scalardb-access-control.md | Designing accounts, grants or row-level access |
| Spring Boot wiring | @rules/scalardb/spring-boot-integration.md | Wiring ScalarDB into a Spring Boot service |
| Java best practices (transaction lifecycle, threading, logging) | @rules/scalardb/scalardb-java-best-practices.md | Writing Java application code |
| Schema design (partition keys, clustering keys, indexes) | @rules/scalardb/scalardb-schema-design.md | Designing table schemas |
| Configuration validation (storage, cluster, contact points) | @rules/scalardb/scalardb-config-validation.md | Writing configuration files |

## Quick Reference

Each rule is written out, with its code, in the file named beside it:

- Begin, operate, `commit()`; catch `*ConflictException` **before** its parent `*Exception`, roll back
  and retry; never roll back on `UnknownTransactionStatusException` (JDBC: error code 301);
  `commit()` a read-only transaction too — @rules/scalardb/scalardb-exception-handling.md
- JDBC: `setAutoCommit(false)` first, then the same lifecycle — @rules/scalardb/scalardb-jdbc-patterns.md
- Use builder pattern (`Get.newBuilder()...`) — never deprecated constructors
- Use `Insert`/`Upsert`/`Update` — never deprecated `Put`
