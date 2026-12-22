# samples

Eleven self-contained projects the toolkit is exercised against. Each has its own README; this page
says what each one is for and which rules apply before touching it.

| Sample | What it is | Exercised by | Run / check |
|--------|------------|--------------|-------------|
| [`ec-monolith/`](ec-monolith/README.md) | Spring Boot + JPA EC monolith with planted technical debt and OWASP issues (README in Japanese; the reports it yields are Japanese too) | `/architect:pipeline` and `/architect:start` on the legacy path (`docs/getting-started.md`); the committed DDD reference set in `expected-reports/` backs `docs/ddd-coverage.md` | `./gradlew bootRun` after `docker-compose up -d` (MySQL); `python3 samples/ec-monolith/reference-set.test.py` |
| [`legacy-ui-shop/`](legacy-ui-shop/README.md) | Runnable JSP + jQuery shop with planted UI/UX defects; `planted-defects.json` is the answer key | `/architect:analyze-ui`, `/architect:evaluate-ux`; the committed UI reference set in `expected-reports/` | `./gradlew run`; `python3 samples/legacy-ui-shop/reference-set.test.py` |
| [`scalardb-transaction-tests/`](scalardb-transaction-tests/README.md) | Executable evidence for the `rules/scalardb/*.md` transaction rules on a real ScalarDB engine over in-process SQLite | Cited by `rules/scalardb/scalardb-cross-service-transactions.md`, `rules/scalardb/scalardb-crud-patterns.md`, `generate-scalardb-code`, `scalardb:scaffold` | `./gradlew integrationTest` (34 tests; needs network for dependencies, so not in `tools/run-tests.sh`) |
| [`scalardb-interface-patterns/`](scalardb-interface-patterns/README.md) | Probes of which ScalarDB interface serves which transaction, against real ScalarDB Cluster nodes in Docker on both deployment patterns (shared cluster; separated clusters with a Transaction Coordinator, also with TLS on every hop and with a database server per service) and on Kubernetes for the shared cluster as two nodes, where a node is lost or drained, the database crashes and the nodes are cut off from each other: Spring Data JPA / Spring Data JDBC / MyBatis through the PostgreSQL frontend for service-local work, the Microservice Transaction API across services, and ScalarDB SQL's `GLOBAL_TRANSACTION` mode | Cited by `rules/scalardb/scalardb-postgres-frontend-patterns.md` and `rules/scalardb/scalardb-cross-service-transactions.md`; `docs/scalardb-interface-verification/<version>-<pattern>.md` is the committed outcome per ScalarDB version | `op run --env-file license.env -- ./run.sh` (64 probes, those of another pattern skipped; needs Docker, a ScalarDB Cluster license and network, so not in `tools/run-tests.sh`) |
| [`scalardb-access-control/`](scalardb-access-control/README.md) | Probes of ScalarDB Cluster's access control against a real node in Docker with authentication, authorization and attribute-based access control on: accounts, privileges, roles, the ABAC read and write rules, the paths around them, and the statements `tools/lib/scalardb_access_control.py` generates from `example-design.json` | Cited by `rules/scalardb/scalardb-access-control.md`; `/architect:design-scalardb-access-control` | `op run --env-file license.env -- ./run.sh` (45 probes; Docker, a licence with the ABAC option); writes `docs/scalardb-access-control-verification/<version>.md` |
| [`scalardb-oidc-access-control/`](scalardb-oidc-access-control/README.md) | Probes of ScalarDB Cluster with OIDC access tokens, against real nodes and a Keycloak in Docker on both deployment patterns: token authentication, the `scalardb_abac` claim narrowing rows per request, the PostgreSQL frontend, and the interface patterns with access control on | `rules/scalardb/scalardb-access-control.md` (ids prefixed `O:`), `docs/scalardb-oidc-access-control.md`, `/architect:design-scalardb-access-control` | `op run --env-file license.env -- ./run.sh` (Docker, a licence with the ABAC option); results in `docs/scalardb-access-control-verification/` |
| [`sql-migration-shop/`](sql-migration-shop/README.md) | Static PostgreSQL schema plus MyBatis / JDBC / JPA / batch SQL, each statement planted to exercise one migration decision; the README holds the answer key | `/architect:design-sql-migration`, `implement-sql-migration`, `verify-sql-migration` smoke runs | Nothing to build |
| [`legacy-order-desk/`](legacy-order-desk/README.md) | A deliberately small Struts / JSP / JDBC order system with no automated tests, hiding what a discovery pass has to find: a role-restricted action, a rare discount branch, a side effect after commit, a trigger, a batch nothing starts, configuration the code never reads | `/architect:discover-behaviors` onward; the fixture under `skills/common/system-migration/tests/fixtures/baseline/` points at it | Not meant to be built or run — it is read |
| [`migration-shop/`](migration-shop/README.md) | A legacy system with almost no tests, its rearchitected replacement, and a migration project comparing the two, with ten faults seeded into the replacement and nine ways of concealing one; `ground-truth.json` says what each has to produce | The system-migration tools (`rules/migration/system-migration.md`); `tools/lib/migration_sample.test.py` runs it | `python3 samples/migration-shop/evaluate.py` (Python 3 only, loopback only, no model) |
| [`python-portability/`](python-portability/README.md) | One small Python report job twice: as written for a single Linux host (`unsafe/`), and for native Windows, macOS and Linux (`portable/`) | `rules/delivery/python-portability.md`, `/architect:portable-python`, `tools/lib/python_portability.py` | `python3 samples/python-portability/portable-sample.test.py`; `python3 tools/lib/python_portability.py scan samples/python-portability/unsafe` |
| [`property-testing/`](property-testing/README.md) | One aggregate with two invariants, a property test per invariant on the default library, the example tests beside them, JaCoCo and PIT | `rules/delivery/property-testing.md`, `docs/property-testing-frameworks.md`; the sample another library is evaluated against | `./verify.sh` (JDK 17 and network for dependencies, so not in `tools/run-tests.sh`) |

## Ground rules

- **Two of these are applications with deliberate defects** — `ec-monolith` and `legacy-ui-shop`. Do not
  fix, reformat or "clean up" their source: the debt is the test input, and `legacy-ui-shop` pins
  file and line numbers in `planted-defects.json` (its `reference-set.test.py` checks every line
  still points at its construct).
- **`expected-reports/` is committed skill output**, not hand-written documentation. Regenerate it
  per the sample's README when a skill or a ScalarDB bump changes an artifact's shape; the two
  `reference-set.test.py` suites (discovered by `tools/run-tests.sh`, see `docs/test-suites.md`)
  reject a stale or stray file.
- **`migration-shop` seeds its faults on purpose.** Do not repair `target/services.py`, and do not
  edit `project/` to make a case pass: the project was written by hand to the schemas, its baseline
  and results come from running the two programs, and `evaluate.py` fails when a seeded fault is no
  longer reported or a concealment is no longer caught. `legacy-order-desk` hides its findings in
  the same way; leave the disagreement between its code and its configuration in place.
- **`scalardb-transaction-tests` is real code** and may be refactored freely — as long as
  `./gradlew integrationTest` stays green, because every rule it backs was written or corrected
  when one of its tests failed.
- **`scalardb-interface-patterns` asserts what a ScalarDB version does**, so a probe that fails
  after a version bump is a finding: change the claim and the rule that cites it together, never
  the assertion alone, and commit the new result files under `docs/scalardb-interface-verification/`.
- **`scalardb-access-control` does the same for users, privileges, roles and ABAC**; its result
  files are under `docs/scalardb-access-control-verification/`, and a changed claim also changes
  `tools/lib/scalardb_access_control.py` when the checker models it.
  **`scalardb-oidc-access-control` extends both to OIDC tokens**: it reruns the interface patterns
  with access control on and writes `<version>-oidc-<pattern>.md` into the same folder.
- **One build setup.** The six Gradle projects share the same Gradle 8.6 wrapper and target
  Java 17; `build/` and `.gradle/` are ignored in each. Dependency versions are resolved per
  `rules/delivery/dependency-versions.md` and recorded in the sample's `build.gradle` or README.
