# ScalarDB OIDC Access-Control Probes

What ScalarDB Cluster does when callers arrive with OIDC access tokens: who a token authenticates
as, how its `scalardb_abac` claim narrows the rows a request reads and writes, and how the
interface patterns of `samples/scalardb-interface-patterns/` behave with access control on.
Asserted against running clusters and a real identity provider (Keycloak).
`rules/scalardb/scalardb-access-control.md` cites these probes with the prefix `O:`, and
`docs/scalardb-oidc-access-control.md` is the implementation guide written from them.

```bash
cp license.env.example license.env     # point each line at your secret manager
op run --env-file license.env -- ./run.sh              # both patterns
op run --env-file license.env -- ./run.sh separated    # one pattern: shared | separated
SCALARDB_VERSION=<new version> op run --env-file license.env -- ./run.sh
```

`run.sh` generates statements and token claims from `example-design.json` with the toolkit's
checker, builds a Keycloak realm from them, starts Keycloak, PostgreSQL and ScalarDB Cluster in
Docker for each pattern, runs the probes, writes
`docs/scalardb-access-control-verification/<version>-oidc-<pattern>.md` and removes the containers.
It needs Docker, Java 17, Python 3, and a ScalarDB licence that includes the Enterprise Premium
Option for attribute-based access control; the default cluster image is the `-with-abac-` one,
which is not public, and the Transaction Coordinator image is published for `linux/amd64` only.
The licence is read from the environment and never written to a file. The Keycloak administrator
and the realm's one person have fixed passwords in `docker-compose.*.yml` and
`keycloak/make_realm.py`: fixtures of throwaway local containers, not credentials.

| Pattern | Stack | Probes |
|---------|-------|--------|
| `shared` | Keycloak, one ScalarDB Cluster node with authentication, ABAC, OIDC and the PostgreSQL frontend on | Groups A to G and I, 63 probes |
| `separated` | Keycloak, one cluster per service with its own users, a Transaction Coordinator | Group H, 6 probes |

| Group | Probes | What is asserted |
|-------|--------|------------------|
| A. Authentication | A1–A12 | Which tokens authenticate and as whom; every refusal is the same error; a superuser cannot use OIDC; a token is checked on every request and dies on expiry |
| B. Privileges | B1–B3 | The token's user holds that user's privileges; no token administers |
| C. Claim narrowing | C1–C13 | The claim replaces the user's tag per request, cannot widen it, is checked lazily, bounds explicit tags, sets the default row tag, and does not make a token read-only by empty write lists |
| D. Passing the token | D1–D8 | The per-thread holder, operation attributes, SQL `WITH`; the claim is per operation and a transaction is not bound to its user |
| E. PostgreSQL frontend | E1–E9 | Password login; a token as the password; the ignored user name; refusals as `28P01`; the session ending with the token |
| F. Cross-service transactions | F1–F8 | Branches of different users commit together; a refused branch; the transaction id as the only handle; SQL and CRUD branches mixed |
| G. Service-local stacks | G1–G7 | Spring Data JPA, Spring Data JDBC and MyBatis over the frontend as a password user and per end-user token; what a connection pool does to identity |
| H. Separated clusters | H1–H6 | Users per cluster; branches authorized where they run; the Transaction Coordinator authenticating nobody |
| I. A generated OIDC design | I1–I3 | `tools/lib/scalardb_access_control.py` turns `example-design.json` into statements and claims; applied, every verification case gives the outcome the checker computed |

Groups F, G and H are the earlier sample's groups B/E/G, A and F with access control on; a probe
there and its counterpart here are meant to be read side by side.

## Layout

| Path | What it is |
|------|------------|
| `example-design.json` | An access-control design with OIDC: one service user, four token profiles, 16 verification cases |
| `keycloak/make_realm.py` | Writes `keycloak/realm.json` (ignored by git): one client per token shape, and one per token profile of the design |
| `cluster/` | Node and Coordinator settings for both patterns |
| `src/test/java/com/example/oidc/` | The probes; `Fixture.java` is the schema, users and policy they share, `Env.java` the connections |

## After a ScalarDB version bump

Run with `SCALARDB_VERSION=<new>` and compare the new result files with the previous ones. A probe
that fails is a finding, not a broken test: the behaviour changed. Change the claim (the test's
display name and assertion), the sentences of `rules/scalardb/scalardb-access-control.md`,
`rules/scalardb/scalardb-postgres-frontend-patterns.md` and `rules/scalardb/scalardb-cross-service-transactions.md`
that cite it, `docs/scalardb-oidc-access-control.md`, and, when the checker's model is affected,
`tools/lib/scalardb_access_control.py` with its suite, together. Commit the new result files.

A failed run's result file ends with **Rule lines to revisit**: the lines of the rule files that
cite each failed probe, from `tools/lib/probe_citations.py`. The same tool lists which probe backs
which rule line (`map`), and its suite fails when a rule cites a probe this sample no longer runs.
`unbacked` lists the reverse: the passages of those rules that report an observation and cite no
probe, which is where the next probe comes from.

## Not measured

Wire encryption (off here, required in production); more than one node per cluster; signing-key
rotation and the JWKS caches; `scalar.db.cluster.auth.oidc.abac.enabled=false`; an identity
provider other than Keycloak; refresh-token flows; audit records of access decisions; performance.
