---
description: |
  Design an analytics platform on ScalarDB Analytics with Apache Spark: the catalog server, the data
  catalog over ScalarDB and other databases, and the limits of what analytics can read. ScalarDB projects
  with analytical queries only.
model: sonnet
---

# ScalarDB Analytics Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

- An analytics architecture on ScalarDB Analytics: the catalog server, its metadata database and the
  Apache Spark cluster that runs the queries, with where each is deployed
- The universal data catalog: which data sources are registered, and the catalog / data source /
  namespace / table mapping of each
- The analytical queries the design serves, with the data sources each one reads and what it costs
  (a ScalarDB data source is read by a full scan)
- What the analytics side can and cannot see of the transactional data, stated plainly: isolation,
  encryption, freshness
- The edition (Community or Enterprise Option), and with the option its licence key and metering setup

## Decision Criteria

- Ground the design in the version-pinned OKF knowledge bundle (@rules/knowledge/okf-knowledge-bundle.md): read
  `scalardb-analytics/` of the pinned ScalarDB release only (`design.md`, `deployment.md`,
  `deploy-scalardb-analytics-server.md`, `configurations.md`, `reference-data-source.md`,
  `run-analytical-queries.md`, `authentication-and-authorization.md`). The facts below are the 3.20
  line; quote the pinned page, not this skill.
- **Three components, one query engine.** The ScalarDB Analytics server hosts the universal data
  catalog and keeps it in a metadata database; the query engine plugin connects an engine to the
  catalog. "ScalarDB Analytics currently supports Apache Spark as its query engine" — design no other
  engine, and resolve the Spark and Scala versions from the pinned `requirements.md`
  (@rules/delivery/dependency-versions.md).
- **The catalog server is a single instance.** "Currently, the ScalarDB Analytics server does not have
  a clustering feature", so its availability is a restart, not a failover: state the recovery time and
  what a query in flight does, and back up the metadata database.
- **A ScalarDB data source is read through ScalarDB Core, not through ScalarDB Cluster.** Features that
  exist only in Cluster "(such as encryption) cannot be used with the ScalarDB data source": a table
  encrypted by Cluster is not readable in the clear here, and the analytics side needs its own
  network path and credentials to the backing databases. Authorization can be delegated to Cluster
  (`READ` privilege per namespace and table) when Cluster is the authentication backend.
- **Reads are `READ_COMMITTED`, by full scan.** The isolation level is always overridden to
  `READ_COMMITTED`; the data source uses `Scan` with `all()`, which needs cross-partition scan enabled,
  and filtering and ordering are not pushed down. A query therefore reads committed data that may not
  be one consistent snapshot across tables, and its cost grows with table size. The documentation has
  no "timeline consistency" setting — do not design one.
- **Data sources are a closed list per release.** On 3.20: ScalarDB, PostgreSQL, MySQL, Oracle, SQL
  Server, Databricks, Snowflake and DynamoDB (`reference-data-source.md`); a column whose type is not
  supported is left out at registration with a warning. Check every source and column type against the
  pinned page.
- **Name the edition.** Since 3.20 there are two (@rules/scalardb/scalardb-edition-profiles.md): **Community**
  (Apache-2.0; no licence key, no usage metering; `ScalarDbAnalyticsCatalog`) and **Enterprise Option**
  (commercial, contracted separately — Enterprise Premium does not include it; licence key and metering
  required; `ScalarDbAnalyticsCatalogEnterprise`). The bundle's 3.20 pages predate the split and show the
  Enterprise Option settings only, so take the edition's settings from the current official
  `scalardb-analytics/configurations` page. Ask which edition the project uses when it is not recorded;
  the documentation names no functional difference, and what support the commercial licence adds is a
  question for Scalar (@rules/reports/open-questions.md).
- **ScalarDB Analytics Labs is a different product** (a DuckDB-based CLI, a Labs release in the bundle
  under `products/scalardb-analytics-labs/`). It is out of scope here and never a substitute for the
  Spark-based product in a design.

## Steps

1. Read `scalardb-schema.md`, and `scalardb-applicability.md` and the NFRs when present, for the
   analytical questions the business asks, their freshness and their data volume.
2. List the data sources and check each against the pinned supported list; for a ScalarDB data source
   note whether Cluster-only features (encryption) are in use on the tables to be read.
3. Design the catalog (catalog → data source → namespace → table) and who may read what.
4. Place the three components and the metadata database; state the single-instance consequence.
5. For each analytical query, name the tables scanned and the expected size; move a query that cannot
   afford a full scan to a read model in `scalardb-schema.md` instead.
6. Record the edition; with the Enterprise Option, design the licence key's delivery and the metering
   storage.
7. Write the report; hand the components to `/architect:design-infrastructure` and
   `/architect:estimate-cost`, which read it when it exists.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/scalardb-schema.md | Required | /architect:design-scalardb |
| reports/00_requirements/scalardb-applicability.md | Recommended | /architect:define-requirements |

## Progress Registry

Before the first step, record `design-scalardb-analytics` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Output

| File | Content |
|------|---------|
| `reports/03_design/scalardb-analytics-design.md` | Components and placement, the data catalog, the queries with the tables each scans, the limits (isolation, encryption, single instance), the edition |

Output language and frontmatter: @rules/reports/output-conventions.md.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-scalardb | Input source |
| /architect:design-infrastructure | Places the catalog server, its metadata database and the Spark cluster when this report exists |
| /architect:estimate-cost | Sizes and prices them when this report exists |
