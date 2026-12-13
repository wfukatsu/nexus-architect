# ScalarDB Access-Control Probes

What ScalarDB Cluster's users, roles and privileges and its attribute-based access control
actually do, asserted against a running cluster. `rules/scalardb/scalardb-access-control.md` cites these
probes by id, and `/architect:design-scalardb-access-control` designs from that rule.

```bash
cp license.env.example license.env     # point each line at your secret manager
op run --env-file license.env -- ./run.sh
SCALARDB_VERSION=<new version> op run --env-file license.env -- ./run.sh
```

`run.sh` starts one ScalarDB Cluster node over PostgreSQL in Docker with
`scalar.db.cluster.auth.enabled=true` and `scalar.db.cluster.abac.enabled=true`, runs 45 probes,
writes `docs/scalardb-access-control-verification/<version>.md` and removes the containers. It
needs Docker, Java 17, and a ScalarDB licence that includes the Enterprise Premium Option for
attribute-based access control; the default image is the `-with-abac-` one, which is not public.
The licence is read from the environment and never written to a file.

| Group | Probes | What is asserted |
|-------|--------|------------------|
| A. Accounts | A1–A6 | The initial `admin`/`admin` superuser, a new user holding nothing, superuser-only administration, and that any user lists all users and grants |
| B. Privileges | B1–B8 | Table and namespace scope, the grants ScalarDB refuses (insert-only, write-only), schema privileges apart from data privileges, the grant option, revocation and the cache |
| C. Roles | C1–C5 | Privileges through roles, the hierarchy, a refused cycle, the admin option, dropping a role |
| D. Attribute-based access control | D1–D16 | The read and write rules, group inheritance, fail-closed behaviour for an untagged user and an untagged row, the silent no-op on an unreadable row, the default row tag, tag bounds, that a writer can lower a tag, superuser bypass |
| E. Other paths | E1–E4 | The backend database reads everything; passwords are not stored in clear; the CRUD API enforces the same privileges and policies |
| F. A generated design | F1–F6 | `tools/lib/scalardb_access_control.py` turns `example-design.json` into statements; every one is accepted by the cluster, and the design's own verification cases hold |

Group F is what ties the toolkit's checker to the product: the checker decides each verification
case from its model of ScalarDB, and the probes run the same cases on the cluster.

## After a ScalarDB version bump

Run with `SCALARDB_VERSION=<new>` and compare the new result file with the previous one. A probe
that fails is a finding, not a broken test: the behaviour changed. Change the claim (the test's
display name and assertion), the sentence of `rules/scalardb/scalardb-access-control.md` that cites it, and,
when the checker's model is affected, `tools/lib/scalardb_access_control.py` with its suite —
together. Commit the new result file.

A failed run's result file ends with **Rule lines to revisit**: the lines of the rule files that
cite each failed probe, from `tools/lib/probe_citations.py`. The same tool lists which probe backs
which rule line (`map`), and its suite fails when a rule cites a probe this sample no longer runs.
`unbacked` lists the reverse: the passages of those rules that report an observation and cite no
probe, which is where the next probe comes from.

## Not measured

One node (so nothing about how fast a revoke reaches another node beyond the cache setting); OIDC
and token claims; wire encryption; ABAC through the PostgreSQL frontend; namespace policies; audit
records of access decisions; performance under a policy.
