# ScalarDB Access-Control Verification

What ScalarDB Cluster's access control does, measured on a running cluster by
`samples/scalardb-access-control/` (45 probes). This page is the summary; the files under
`docs/scalardb-access-control-verification/` are what the sample writes on each run. The design
rules drawn from it are `rules/scalardb-access-control.md`.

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

## Runs

| ScalarDB | Probes | Result | File |
|----------|--------|--------|------|
| 3.20.2 | 45 | 45 passed | [3.20.2.md](scalardb-access-control-verification/3.20.2.md) |

## Not measured

One node only; OIDC and token claims; wire encryption; ABAC through the PostgreSQL frontend;
namespace policies; audit records of access decisions; performance under a policy. Attribute-based
access control is an Enterprise Premium Option and a preview feature: confirm its status in the
bundle before a design depends on it.

## Running it again

```bash
cd samples/scalardb-access-control
SCALARDB_VERSION=<version> op run --env-file license.env -- ./run.sh
```
