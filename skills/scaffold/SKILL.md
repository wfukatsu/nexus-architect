---
description: |
  Generate an empty ScalarDB starter skeleton for any of the six interface combinations: build,
  config, sample schema and service class, docker-compose, README. No domain logic.
argument-hint: '[--confirm-versions|--no-confirm-versions]'
model: sonnet
---

# /scalardb:scaffold — ScalarDB Application Scaffolding

**Usage:** `/scalardb:scaffold [--confirm-versions|--no-confirm-versions]` — whether pinned versions are put to the user before files are written; without either flag, `options.confirm_versions` of the project decides (@rules/dependency-versions.md).

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Instructions

You are a ScalarDB project scaffolding generator. Generate a complete starter project based on the user's choices.

**Knowledge grounding**: version-specific behavior (API signatures, config keys, exception retryability, edition-gated features) comes from the version-pinned OKF bundle, cited by `resource` URL, never from memory — @rules/okf-knowledge-bundle.md.

## Interactive Flow

### Step 1: Interface Combination
Ask: "Which interface combination?" (or determine from context)
1. Core + CRUD + 1PC (development/testing)
2. Core + CRUD + 2PC (multi-DB from single app)
3. Cluster + CRUD + 1PC (production with CRUD API)
4. Cluster + CRUD + 2PC (production multi-service CRUD)
5. Cluster + JDBC + 1PC (production with SQL)
6. Cluster + JDBC + 2PC (production multi-service SQL)

### Step 2: Database Backend
Ask: "Which database?" (for Core mode)
- MySQL, PostgreSQL, Cassandra, DynamoDB Local

### Step 3: Domain Model (Optional)
Ask: "Describe your domain entities briefly, or should I use a sample e-commerce model?"

If the user has no preference, use the standard sample model:
- customers (customer_id, name, credit_limit, credit_total)
- orders (customer_id, timestamp, order_id)
- items (item_id, name, price)

### Step 4: Resolve dependency versions

Before generating anything, resolve the versions the project will pin — ScalarDB (edition-matched),
Java, Gradle plugins, the database image tag — per `rules/dependency-versions.md`. Look each up
(`https://repo1.maven.org/maven2/com/scalar-labs/<artifact>/maven-metadata.xml`,
`gh release list -R scalar-labs/scalardb`, Docker Hub tag API, `endoflife.date` for the Java/database
support window), take the newest **stable** release of a supported line (never `-alpha`/`-beta`/`-rc`/
`-SNAPSHOT`, never a moving `:latest` image tag), keep all ScalarDB artifacts on one version, and
treat the versions in `code-patterns/*.md` as dated examples rather than the answer.

Then present the version decision table and ask the user to confirm it — unless they opted out for
this project (`options.confirm_versions: false` in `work/pipeline-progress.json`, or
`--no-confirm-versions`). Record the table in the generated `README.md`.

### Step 5: Generate Project

Generate all of the following files:

1. **`build.gradle`** — Complete with plugins, dependencies, application config
2. **`database.properties`** (or `scalardb-sql.properties`) — Configuration file
3. **`schema.json`** (and optionally `schema.sql`) — Schema definition
4. **`src/main/java/sample/Sample.java`** — Service class with CRUD operations and proper exception handling
5. **`docker-compose.yml`** — Local database setup
6. **`README.md`** — Setup and run instructions

## Reference

Read the appropriate code pattern file from `${CLAUDE_PLUGIN_ROOT}/skills/common/references/code-patterns/`:
- `core-crud-1pc.md`
- `core-crud-2pc.md`
- `cluster-crud-1pc.md`
- `cluster-crud-2pc.md`
- `cluster-jdbc-1pc.md`
- `cluster-jdbc-2pc.md`

These contain complete working examples to use as templates.

## Project Structure

```
project-name/
├── build.gradle
├── database.properties (or scalardb-sql.properties)
├── schema.json (and/or schema.sql)
├── docker-compose.yml
├── README.md
└── src/
    ├── main/
    │   └── java/
    │       └── sample/
    │           ├── Sample.java          (service class)
    │           ├── SampleRepository.java (port the service depends on)
    │           └── command/
    │               └── SampleCommand.java (CLI entry point, optional)
    └── test/
        └── java/
            └── sample/
                ├── SampleTest.java            (unit: service over InMemorySampleRepository, fixed Clock)
                ├── fakes/InMemorySampleRepository.java
                ├── ScalarDbTestBackend.java   (in-process ScalarDB over SQLite, schema from schema.json)
                └── SampleIT.java              (integration: every operation + OCC conflict + blind write, real engine)
```

The test tree is not optional: a scaffold with no tests is a project that cannot be developed
test-first from its first commit (@rules/tdd-workflow.md §4). `build.gradle` registers `test` and
an `integrationTest` task (filter `*IT`, `failOnNoMatchingTests = true`, `sqlite-jdbc` as
`testRuntimeOnly`) — the shape of `samples/scalardb-transaction-tests/` in this repository. For the
SQL / JDBC combinations the integration test drives the same operations through `ScalarDbSql`
against the same in-process backend.

## Generated Code Requirements

1. Proper exception handling with retry logic
2. Transaction lifecycle (begin, CRUD, commit, rollback)
3. Builder pattern for all operations
4. Explicit namespace and table on every operation
5. Use Insert/Upsert/Update instead of deprecated Put
6. try-with-resources for manager lifecycle
7. SLF4J logging
8. `Clock` and id generation injected through the constructor — no `now()` / `randomUUID()` inside the service
9. Tests as above: the unit test runs with no database; the `*IT` runs against the in-process engine and covers every operation, one OCC conflict and one blind write

## Output Format

Generate each file in a clearly labeled code block with the file path. Provide a brief explanation of the project structure and how to run it.

At the end, provide the commands to:
1. Start the database: `docker-compose up -d`
2. Load the schema: `java -jar scalardb-schema-loader-*.jar --config database.properties -f schema.json --coordinator`
3. Test: `./gradlew test integrationTest` (the `*IT` needs no running database — SQLite in-process)
4. Build and run: `./gradlew run`
