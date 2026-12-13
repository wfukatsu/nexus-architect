# ScalarDB Access-Control Verification

What ScalarDB Cluster's access control does, measured on a running cluster by
`samples/scalardb-access-control/` (45 probes: users, privileges, roles, ABAC) and
`samples/scalardb-oidc-access-control/` (69 probes: OIDC tokens and their claims, the PostgreSQL
frontend, cross-service transactions and separated clusters with access control on). This page is
the summary; the files under `docs/scalardb-access-control-verification/` are what the samples
write on each run. The design rules drawn from them are `rules/scalardb/scalardb-access-control.md`, and how
to implement per-end-user narrowing with OIDC is `docs/scalardb-oidc-access-control.md`.

日本語: [scalardb-access-control-verification_ja.md](scalardb-access-control-verification_ja.md).

## What a design has to know

| Finding | Probe | Consequence |
|---------|-------|-------------|
| A superuser passes every privilege check and every ABAC policy | D1 | No administrator is unable to read data; keep superusers few and alert on their use |
| `INSERT` cannot be granted without `UPDATE`, and a write needs `SELECT` | B2, B3 | There is no append-only or write-only account |
| A connection to the backend database reads every row whatever its tag | E1 | Privileges and policies bind ScalarDB users only; the backend's credentials and network reach are part of the design |
| A user who can write a row can lower its data tag | D11 | Write access is declassification authority |
| An untagged user reads nothing; an untagged row is invisible | D2, D6 | The policy fails closed; a load that leaves tags null hides rows |
| `UPDATE` and `DELETE` of an unreadable row succeed and change nothing | D8 | Application code cannot treat "no error" as "done" |
| An `INSERT` on an unreadable row's key fails with a conflict | D15 | The existence of a key is disclosed |
| Any user lists all users and reads their grants | A5 | Account names and grants are not confidential |
| The initial superuser is `admin` with the password `admin` | A2 | Rotate before the cluster is reachable |
| Group access flows from parent to child only | D5 | Tag a row with the narrowest group that should read it |
| The default row tag is the level alone | D9, D16 | Have the writing service set the tag explicitly |
| A level named `INT`, a namespace named `roles` | F1 | Keywords are syntax errors; apply generated statements to a test cluster first |

## With OIDC tokens

Probe ids in this table are those of `samples/scalardb-oidc-access-control/`.

| Finding | Probe | Consequence |
|---------|-------|-------------|
| The token's `scalardb_abac` claim replaces the user's tag for the request; what it does not list is not held | C1 … C3 | One ScalarDB user per service, the end user in the claim |
| A claim narrows and never widens, and it is checked at the first statement on the policy's table, not at login | C4, C6, C12 | Test every token profile; authentication proves nothing about the claim |
| Empty write lists do not make a token read-only | C10 | A read-only caller maps to a user without write privileges |
| A token is validated on every request and cannot be withdrawn before it expires | A10 | The token lifetime is the revocation time |
| A superuser cannot authenticate with OIDC | A6 | Administration stays on passwords |
| The claim is evaluated per operation, and a transaction is not bound to the user who began it | D6, D7 | One token per unit of work; the transaction id is a bearer handle |
| Any authenticated user with the transaction id commits or rolls back the whole transaction | F4, F5 | The id stays between the participating services |
| The Transaction Coordinator accepts `begin`, `commit` and `rollback` with a string that is not a token | H5 | Only the services reach it on the network |
| Each separated cluster holds its own users; a branch is authorized where it runs | H1 … H4 | Design users and tokens per cluster |
| Through the PostgreSQL frontend the token is the password, the user name is ignored, and the session dies with the token | E2, E3, E6 | Per-end-user sessions are opened per request and not pooled |
| JPA, Spring Data JDBC and MyBatis run unchanged on such a session | G1 … G6 | The service-local pattern holds with access control on |
| The checker's generated statements and claims, applied, give its computed outcome for all 16 cases of the example design | I1 … I3 | Generate, apply to a test cluster, run the cases |

The patterns of `samples/scalardb-interface-patterns/` were run again with access control on:
service-local stacks over the PostgreSQL frontend (its group A; here G), the Microservice
Transaction API and SQL `GLOBAL_TRANSACTION` mode (its B, E and G; here F), and separated clusters
with a Transaction Coordinator (its F; here H). All of them hold; what access control adds is in
the table above.

## Runs

| ScalarDB | Sample | Pattern | Probes | Result | File |
|----------|--------|---------|--------|--------|------|
| 3.20.2 | `scalardb-access-control` | shared | 45 | 45 passed | [3.20.2.md](scalardb-access-control-verification/3.20.2.md) |
| 3.20.2 | `scalardb-oidc-access-control` (Keycloak 26.2) | shared | 63 | 63 passed | [3.20.2-oidc-shared.md](scalardb-access-control-verification/3.20.2-oidc-shared.md) |
| 3.20.2 | `scalardb-oidc-access-control` (Keycloak 26.2) | separated | 6 | 6 passed | [3.20.2-oidc-separated.md](scalardb-access-control-verification/3.20.2-oidc-separated.md) |

## Not measured

One node per cluster only; wire encryption; OIDC with `oidc.abac.enabled=false`; signing-key
rotation; an identity provider other than Keycloak;
namespace policies; audit records of access decisions; performance under a policy. Attribute-based
access control is an Enterprise Premium Option and a preview feature: confirm its status in the
bundle before a design depends on it.

## Running it again

```bash
cd samples/scalardb-access-control
SCALARDB_VERSION=<version> op run --env-file license.env -- ./run.sh
cd ../scalardb-oidc-access-control
SCALARDB_VERSION=<version> op run --env-file license.env -- ./run.sh    # both patterns
```
