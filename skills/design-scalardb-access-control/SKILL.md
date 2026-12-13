---
description: |
  Design access control for data in ScalarDB Cluster: accounts, roles and privileges (RBAC),
  row-level attribute-based access control (ABAC), and OIDC token claims that narrow rows per end
  user, with the statements and verification cases. ScalarDB projects only; after design-scalardb.
model: opus
disable-model-invocation: true
---

# ScalarDB Access Control Design

**Usage:** `/architect:design-scalardb-access-control`

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

- Every ScalarDB table classified, with its owning service and whether its rows need different
  readers
- One account per service, operator group and administrative duty, each holding the least it
  needs through roles, and the reason for every privilege that crosses a service boundary
- An explicit decision on attribute-based access control: adopted with its policy, tags and
  tagging plan, or not adopted with what enforces the row-level need instead
- Where callers arrive with an OIDC token: which ScalarDB user a token maps to, and per kind of
  caller the claim that narrows that user's rows, with who is trusted to set it
- Every path to the data that does not pass through these controls, and what closes it
- The statements that apply the design, generated from it, and verification cases that say who is
  allowed and who is refused, decided by a tool and not by reading

`/architect:design-security` decides the application's authorization model (who may call which
operation, the ownership predicate, tenant isolation). This skill decides what ScalarDB itself
enforces underneath it. It does not design TLS, encryption at rest or the identity provider; it
states what it needs from them, including the claims the provider must put into a token.

## Decision Criteria

Read @rules/scalardb/scalardb-access-control.md before deciding anything: §2 is how ScalarDB behaves,
measured, and §3–§4 are the rules. Three behaviours shape most designs and are easy to assume
wrongly:

- A superuser passes every privilege check and every ABAC policy. There is no account
  administrator who cannot read data.
- `INSERT` is never granted without `UPDATE` and `SELECT`. An append-only or write-only account
  does not exist.
- A connection to the backend database reads everything. The design is incomplete until that path
  is closed by something named.
- A transaction id is a bearer handle: any authenticated caller that holds it works in the
  transaction and can commit it or roll it back, and the Transaction Coordinator checks no token.

| Question | How to decide |
|----------|---------------|
| Is authentication and authorization available? | From the edition decision (@rules/scalardb/scalardb-edition-profiles.md). Community: stop, report that this design needs Enterprise Standard or Premium, and name `/architect:select-scalardb-edition` |
| Table-level or namespace-level grant? | Table-level. Namespace-level only where the grantee owns every table of the namespace, present and future |
| Role or direct grant? | Role. A direct grant is for one account's exception and carries its reason |
| Does a table need row-level control? | Only when rows of the same table have different permitted readers or writers and splitting the table would break a query or a transaction the design needs |
| Adopt ABAC? | When a table needs row-level control and the project holds the Enterprise Premium Option and accepts a preview feature. That acceptance is the user's: ask (@rules/reports/open-questions.md), never assume. Otherwise design the alternative: separate tables or namespaces with their own grants, or an application predicate with a test per rule |
| Level, compartment or group? | Ordered sensitivity is a level; all-or-nothing need-to-know is a compartment; nesting organisation or geography is a group |
| Who sets a row's tag? | The writing service, explicitly. The default row tag is the level alone unless a compartment or group is marked `row` |
| `USERPASS` or `OIDC`? | What `/architect:design-security` chose for service identity. OIDC when the rows a request may touch depend on the end user and an identity provider already issues their tokens; `USERPASS` for a service with no end user, for migrations and for every superuser, which cannot use OIDC |
| One ScalarDB user per end user, or one per service? | One per service, with the end user in the token's `scalardb_abac` claim (rule §4.12). A ScalarDB user per person is for the few people who connect themselves |
| How does the token reach ScalarDB? | Per request: the per-thread holder or operation attributes. A connection-bound token (connection property, PostgreSQL frontend) only where one identity per connection is what is wanted (rule §4.16) |

A fact about a ScalarDB version or edition that the rule does not carry is checked against the
pinned bundle (@rules/knowledge/okf-knowledge-bundle.md) and marked unverified when the bundle could not be
read. ABAC's detailed pages are an overview in the English documentation; what the rule states was
measured by `samples/scalardb-access-control/` and, for OIDC, `samples/scalardb-oidc-access-control/`
on the version their results name. For another version, say so in the report and recommend running
the samples. Configuration and application code for OIDC are in @docs/scalardb-oidc-access-control.md.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/scalardb-schema.md | Required | /architect:design-scalardb — the namespaces and tables |
| reports/03_design/scalardb-edition-selection.md | Required | /architect:select-scalardb-edition |
| reports/08_infrastructure/security-design.md | Recommended | /architect:design-security — data classification, service identity, tenant isolation |
| reports/01_analysis/actors-roles-permissions.md | Recommended | /architect:analyze — the human roles |
| reports/03_design/target-architecture.md | Recommended | /architect:design-microservices — the services, and shared or separated clusters |

Without the schema there is nothing to grant on: stop and name `/architect:design-scalardb`.
Without the security design, classify the tables here and record that the classification was made
without it.

## Progress Registry

Before the first step, record `design-scalardb-access-control` in the project's
`work/pipeline-progress.json` as `in_progress` (`plugin: architect`, `started_at`); at the end,
`completed` (or `failed`) with `outputs` and a one-line `summary`
(@skills/common/progress-registry.md § The `in_progress` Contract). The status dashboard, the
token-usage ledger and the audit log read nothing else: a phase that skips the first write has its
spend recorded as `_unassigned` and never shows as running. A project without the registry
(`/architect:init-output` never ran) gets none from this skill; the hooks are inert there.

## Step 1: Inventory and Classify

List every table from the schema with its namespace, owning service and classification. Take the
classification from the security design when it has one. Mark a table `row_level` only by the test
in Decision Criteria, and write down the rule in business words ("a region's support staff read
only that region's notes").

List the callers: each service, each group of people who reach data through ScalarDB (support,
operations, analysts), the schema migration, and administration. A caller the inputs do not
describe is asked about, not invented.

## Step 2: Design Accounts, Roles and Grants

Following rule §4:

1. Roles per data set and job; nest a writer role under its reader role rather than repeating
   grants.
2. One user per service (`kind: service`), holding roles for its own tables. For each table of
   another service it reaches, write the reason in `cross_service`; if the reason is a
   transaction that spans services, check that it matches the transaction design.
3. Users for people by duty (`operator`, `analytics`), a `migration` user for schema changes that
   holds schema privileges and no data privilege, and the superusers (`administrator`,
   `break_glass`), as few as the organisation can run with.
4. `auth`: the method, wire encryption, how the initial `admin` is handled, and how long a revoked
   privilege can still be served with what is done when that is too long.

## Step 3: Decide Attribute-Based Access Control

For each `row_level` table apply the Adopt ABAC criterion. Record the decision and its reason
either way.

- **Adopt**: design the policy per rule §4.6–4.8: levels with gapped numbers, compartments,
  groups and their parents; the tables or namespaces it applies to; a tag for every account that
  holds a privilege on those tables (an account with the privilege and no tag reads nothing);
  `tagging` with who sets the tag, how existing rows are loaded and tagged, and who may lower a
  tag.
- **Not adopted**: for each `row_level` table, `row_level_alternative` names the mechanism and
  where it is tested.

Application consequences go in the report for the implementation to pick up: the data tag column
cannot be filtered or ordered on; an update or delete of an unreadable row is a silent no-op; an
insert on an unreadable row's key reveals that the key exists; `Put` and the single-CRUD-operation
transaction manager are unavailable.

## Step 4: Design the Tokens (OIDC only)

Skip this step when no user authenticates with OIDC. Otherwise, following rule §4.12–4.19:

1. `auth.oidc`: the issuer (`https`), the audience, the claim that names the ScalarDB user, whether
   the `scalardb_abac` claim narrows requests (`abac_claims`; on whenever ABAC is adopted and end
   users differ), the access-token lifetime, how the application passes the token, and
   `claim_source`: what the identity provider computes the claim from, and who can change that.
   Values the inputs do not give are asked for (@rules/reports/open-questions.md), not assumed.
2. Mark each user's method. Superusers and accounts with no end user stay `USERPASS`.
3. One `token_profiles` entry per kind of caller: the ScalarDB user it maps to, who receives it,
   and per policy the claim (`level.max`, and the compartments and groups it reads and writes).
   Design each claim from the caller's job, then set the service user's own tag to the union of
   its profiles: the user's tag is the ceiling, and a claim above it is refused.
4. A profile that must not write maps to a user without `INSERT` and `UPDATE`. Empty write lists
   in a claim do not stop an insert.
5. Write into the report what the application must do: forward the caller's token and never build
   one; open per-end-user PostgreSQL frontend sessions per request instead of pooling them; treat
   an authentication error on an open connection as an expired token.

On separated clusters, users and tokens are designed per cluster: each cluster has its own users,
and a branch is authorized by the cluster it runs on.

## Step 5: Close the Other Paths

`bypass_paths` lists every way to the data around these controls with the control that closes it:
`backend_database`, `superuser` and `transaction_id` always; `token_issuer` when a user
authenticates with OIDC; `transaction_coordinator` for separated clusters, where it is network
reach alone that protects commit and rollback; backups, exports, analytics replicas and the
PostgreSQL frontend when the design has them. A
control this design depends on and another design owns is named with its owner.

## Step 6: Write the Verification Cases

For every service account at least one refusal; for every table under a policy at least one
row-level allow and one row-level deny, each with the `row_tag` it is about; for every token
profile at least one refusal, with `token` naming the profile. Prefer the cases a mistake would
produce: the neighbouring service's table, the sibling region's row, the read-only account's
write, the row the service user may read and this caller's token may not.

## Step 7: Write the Design File and Check It

Write `work/scalardb-access-control.json` in the shape of
[reference/design-schema.md](reference/design-schema.md), then:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/scalardb_access_control.py <project> check
```

Fix every error in the design, not in the cases: a case the tool decides differently from its
`expect` means the design does not do what was intended. Read each warning and either change the
design or carry the warning into the report with why it stands. Then generate, never hand-write:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/scalardb_access_control.py <project> sql > <project>/reports/08_infrastructure/scalardb-access-control.sql
python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/scalardb_access_control.py <project> matrix
```

With OIDC users, also generate what the identity provider and the nodes are configured with:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/scalardb_access_control.py <project> claims > <project>/reports/08_infrastructure/scalardb-access-control-claims.json
python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/scalardb_access_control.py <project> properties
```

## Step 8: Write the Report

`reports/08_infrastructure/scalardb-access-control.md`, opening with `## ELI5`
(@rules/reports/eli5-summary.md), then:

1. Scope and what ScalarDB enforces versus what the application and the platform enforce
2. Table inventory with classification, owner and row-level need
3. Accounts and roles, and the effective-privilege matrix from the tool
4. The ABAC decision; when adopted, the policy, a Mermaid diagram of the group hierarchy, the
   user tags and the tagging plan
5. With OIDC: the token profiles as a table (caller, ScalarDB user, level, what it reads and
   writes), the node settings from the tool, what the identity provider must issue, and the
   token lifetime as the revocation time
6. Principles applied (rule §3), one line each on how this design meets it
7. Other paths to the data and their controls
8. Operations: bootstrap order (schema, then the generated statements, then rotation of the
   initial `admin`), credential source, revocation delay, periodic review of grants with
   `SHOW GRANTS` and `SHOW ABAC_USER_TAG_INFO`
9. Consequences for application code (Steps 3 and 4)
10. Verification cases, and how they are run: applied to a non-production cluster, which is also
    the only complete check of the generated statements' syntax and of each token profile's claim
11. Residual risks and what was not verified: the preview status, anything the rule lists as not
    stated or not probed, a ScalarDB version other than the measured one

No password, token or key appears in the report, the design file or the statements file.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/08_infrastructure/scalardb-access-control.md` | The design |
| `reports/08_infrastructure/scalardb-access-control.sql` | The statements, generated, with password placeholders |
| `reports/08_infrastructure/scalardb-access-control-claims.json` | With OIDC users: per token profile, the claims the identity provider issues, generated |
| `work/scalardb-access-control.json` | The design as data, checked by the tool |

## Acceptance Criteria

- `scalardb_access_control.py <project> check` exits 0, and every remaining warning is explained
  in the report
- Every table of the schema appears in the inventory
- No service, operator, analytics or migration account is a superuser
- The ABAC decision is recorded with its reason, and adoption carries the user's acceptance of the
  edition option and the preview status
- The statements file, and with OIDC the claims file, were generated by the tool from the checked
  design
- With OIDC, every token profile has a case it is refused, and the report names who can change
  the claim
- The report states what was not verified

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-scalardb | Input source — the schema |
| /architect:select-scalardb-edition | Input source — the edition, and the ABAC option |
| /architect:design-security | Input source — classification, identity, tenant isolation; this design is what enforces its data-layer rules |
| /architect:review-scalardb, /architect:review-api-security | Downstream reviews |
| /architect:generate-scalardb-code | Downstream — the application consequences of Steps 3 and 4 |
| /architect:design-cutover | Downstream — grants revoked as the fence at cutover |
