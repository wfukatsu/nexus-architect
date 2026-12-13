# ScalarDB Access Control

How to design who may do what to data held in ScalarDB Cluster, with its users, roles and
privileges (RBAC) and its attribute-based access control (ABAC). Read it when a design decides
ScalarDB accounts, grants or row-level access; `/architect:design-scalardb-access-control` applies
it and `tools/lib/scalardb_access_control.py` checks what can be decided from the design file.

A statement here marked with a probe id (A1 … F6) is a claim that
`samples/scalardb-access-control/` asserts against a running cluster; an id prefixed `O:`
(O:A1 … O:I3) is a claim of `samples/scalardb-oidc-access-control/`, which adds an identity
provider and runs both deployment patterns. The latest results are
`docs/scalardb-access-control-verification.md`, and the implementation steps for OIDC are
`docs/scalardb-oidc-access-control.md`. Edition, support status and feature status are
read from the bundle when the decision is made (`rules/knowledge/okf-knowledge-bundle.md`,
`rules/scalardb/scalardb-edition-profiles.md`), not from this file.

## 1. What ScalarDB Provides

| Capability | Edition | What it decides |
|------------|---------|-----------------|
| Authentication and authorization (`scalar.db.cluster.auth.enabled=true`, on the nodes and on every client) | Enterprise Standard and Premium | Who the caller is (`USERPASS` or `OIDC`), and which of `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `TRUNCATE`, `ALTER` they hold on a table or a namespace, directly or through roles |
| Attribute-based access control (`scalar.db.cluster.abac.enabled=true`) | Enterprise Premium **Option**, contracted separately; a preview feature | Which rows a user reads and writes, by comparing the user's tag with the row's data tag |
| Wire encryption, encryption at rest | See the edition rule | Not designed here; this rule only requires wire encryption wherever authentication is on |

Neither is in the Community edition. Without `auth.enabled`, no privilege and no policy is
enforced, and ABAC refuses to run.

## 2. Behaviour a Design Must Account For

Users, privileges and roles:

- With authentication on, the superuser `admin` exists with the password `admin` (A2). A new
  user holds nothing (A3). Only a superuser creates users and roles (A4).
- **A superuser passes every privilege check and every ABAC policy** (D1). There is no
  administrator who manages accounts without also reading all data.
- Any authenticated user lists every user, sees who is a superuser, and reads another user's
  grants (A5). Account names and grants are not confidential inside the cluster.
- A privilege is granted on a table or on a namespace; a namespace grant covers tables created
  later (B1, B6). There is no column-level and no row-level privilege.
- `INSERT` and `UPDATE` are granted together, and a write needs `SELECT` on the same object (B2,
  B3): **there is no insert-only, append-only or write-only account**. `DELETE` is separate (B4).
- Data privileges give no schema power; `CREATE`, `DROP`, `ALTER`, `TRUNCATE` are privileges of
  their own (B5).
- A grant option passes on only what the grantor holds (B7). A role's admin option lets the
  holder give that role to anyone (C4).
- Roles nest; a cycle is refused; dropping a role removes its privileges from its holders (C2,
  C3, C5).
- Privileges are cached per node (`scalar.db.cluster.auth.cache_expiration_time_millis`, 60 s by
  default), and ABAC metadata likewise. A revoke is in force on every node only after the cache
  has expired (B8); the node that ran the revoke has applied it at once in every run so far, which
  no document promises.

Attribute-based access control:

- A policy holds levels (ranked by number), compartments (flat) and groups (a hierarchy), and adds
  one data tag column to each table it is applied to. A tag is `LEVEL:COMP,…:GROUP,…`.
- **Read**: the user's level is at or above the row's, the user holds every compartment of the
  row, and, when the row names groups, the user reaches one of them (D4). **Write**: the same,
  with write access to the compartments and the group (D7).
- Group access flows from parent to child only (D5).
- A user with no tag in the policy reads no row and cannot insert (D2); a row whose data tag is
  null is invisible to every non-superuser (D6). The policy fails closed in both directions.
- A tag does not replace the table privilege: both are checked (D3).
- `UPDATE` and `DELETE` of a row the user cannot read return no error and change nothing (D8). An
  `INSERT` on such a row's key fails with a conflict, which reveals that the key exists (D15).
- A row inserted without a data tag gets the user's row tag: the level alone, unless a compartment
  or group was added `AND ROW` (D9, D16). An explicit tag must lie inside the user's write
  authorization (D10).
- **A user who can write a row can lower its data tag** (D11). ScalarDB has no rule against
  writing down; declassification is controlled by which accounts hold write access, and by the
  application.
- The data tag column cannot appear in a condition or an ordering (D12). The single-CRUD-operation
  transaction manager and `Put` do not support ABAC.
- Only a superuser manages policies and user tags (D13). A read tag or write tag on one statement
  or transaction narrows the user's own tag (D14); an OIDC token's claim does the same per request
  and can only restrict (below).
- The CRUD API enforces the same privileges and policies as ScalarDB SQL (E3, E4).

OIDC access tokens (`AUTH_METHOD OIDC`; the node validates a JWT from one trusted issuer and maps
a claim to a ScalarDB user):

- A token is refused with one error, `DB-AUTH-10006`, whatever is wrong with it: signature,
  audience, a `typ` header other than `at+jwt`, a missing username claim, a user that does not
  exist, a user created for passwords only, or a superuser (O:A2 … O:A7). The error does not say
  which.
- The method belongs to the user: `AUTH_METHOD OIDC` has no password login, `USERPASS, OIDC` has
  both, and **a superuser cannot authenticate with OIDC** (O:A6, O:A8, O:A9). No token
  administers (O:B2).
- A token is validated on every request, so an open connection is refused once its token expires
  (O:A10). Nothing withdraws an issued token earlier.
- The token's user holds that user's privileges, unchanged (O:B1). The `scalardb_abac` claim
  touches ABAC only.
- With `scalar.db.cluster.auth.oidc.abac.enabled=true`, **the claim replaces the user's tag for
  the request**: the level is the claim's `level.max`, and a compartment or group the claim does
  not list is not held (O:C1 … O:C3). A token without the claim is refused even for a table under
  no policy (O:A11); a claim that names no policy reads no row (O:C13).
- A claim narrows and never widens: a level above the user's, a group outside the user's, or a
  write on a group held read-only is refused (`DB-ABAC-10048`, `DB-ABAC-10050`, O:C4, O:C12), and
  so is a claim whose write list is not inside its read list (`DB-ABAC-10052`, O:C5). **The claim
  is checked at the first statement on a table of its policy, not at login** (O:C6, O:E5).
- Writes follow the claim: an explicit data tag must lie inside its write lists (O:C7), and a row
  inserted without a tag gets the claim's level with its write lists (O:C9), where a user's own
  default is the level alone. **Empty write lists do not make a token read-only**: the insert
  succeeds and the row carries the level alone, readable by everyone at that level (O:C10).
- The token reaches the node per thread (`OidcJwtAccessTokenHolder.executeWithToken`, not
  nestable), as attributes on `begin` or on a SQL statement, or fixed for a connection as a
  property (O:D1 … O:D5).
- **The claim is evaluated per operation, not per transaction**, and **a transaction is not bound
  to the user who began it**: with the transaction id, another authenticated user's token reads
  and writes in it with that user's own access, commits it or rolls it back (O:D6, O:D7, O:F4,
  O:F5).
- Through the PostgreSQL frontend a token is given as the password and its claim narrows the
  session (O:E2, O:E7, O:E8). The user name the client sends is ignored (O:E3); a refused token is
  a wrong password, `28P01` (O:E4); the session is refused with `28000` once the token expires
  (O:E6). Spring Data JPA, Spring Data JDBC and MyBatis run unchanged on such a session (O:G1 …
  O:G6), and a connection pool serves the one identity it logged in with (O:G7).
- Branches of different users, each with its own token or password, commit as one Microservice
  Transaction; a branch refused by a privilege or by the claim fails alone and the rollback leaves
  nothing (O:F1 … O:F3, O:F6 … O:F8).

Outside ScalarDB:

- **A connection to the backend database reads every row whatever its tag** (E1). Privileges and
  policies bind ScalarDB users, not the database underneath.
- On the separated-cluster pattern each cluster holds its own users, and a token is accepted only
  where its user exists (O:H1, O:H3). **The Transaction Coordinator authenticates nobody: `begin`,
  `commit` and `rollback` are accepted with a string that is not a token**, so whoever reaches it
  with a transaction id ends that transaction (O:H5). Branches are authenticated by the cluster
  they run on (O:H2 … O:H4).

Not stated by the documentation and not probed: an audit record of access decisions; OIDC with
`oidc.abac.enabled=false`; signing-key rotation and the JWKS caches; more than one node; any
identity provider other than Keycloak. Treat the first as absent and the rest as unknown until
measured.

## 3. Principles and the Rules They Become

| Principle | Rule for a ScalarDB design |
|-----------|----------------------------|
| Least privilege (NIST SP 800-53 AC-6) | One account per service, holding only the privileges its transactions use, on its own tables. A privilege on another service's table carries a written reason; a write to one is the exception a reviewer looks at first |
| Fail-safe defaults (Saltzer and Schroeder) | Nothing is granted by default, and the design keeps it so: no namespace-wide write grant for convenience, no account holding a tag "just in case". Under ABAC every row carries a tag from the moment it is written |
| Separation of duties (SP 800-53 AC-5) | Data access, schema change and access administration are three kinds of account. A service account holds no schema privilege, no grant option and no admin option. Schema changes run as a migration account that does not read business data |
| Privileged accounts (SP 800-53 AC-2, AC-6(5)) | No service, analytics, operator or migration account is a superuser. The initial `admin` password is rotated before the cluster is reachable, superusers are few and named, and their use is alerted on |
| Complete mediation (Saltzer and Schroeder) | Every path to the data is listed with what closes it: the backend database's own credentials and network reach, superuser sessions, the Transaction Coordinator, backups and exports |
| Attribute governance (NIST SP 800-162, SP 800-53 AC-16) | Each level, compartment and group has a meaning and an owner. The design says who sets a row's tag, how existing rows get theirs, and who may lower one |
| Revocation | The design states how long a revoked privilege can still be served (the cache) and what is done when that is too long |
| Verifiability | Every service account has a case it is refused. A design shown only to allow has not been shown to be least privilege |

## 4. Design Rules

1. **Start from the tables.** Classify every ScalarDB table and name its owning service before
   any account is designed. Row-level need is a property of a table: rows of one table that
   different callers may and may not see.
2. **Roles carry privileges; users carry roles.** Grant to roles named for a job on a data set
   (`order_writer`, `order_reader`), and give roles to users. A direct grant to a user is for the
   one-off that has a reason.
3. **Service accounts.** Table-level grants on the service's own tables; a namespace-level grant
   only where the service owns the whole namespace, since it reaches tables created later.
   Because `INSERT` brings `UPDATE` and `SELECT`, a table that must be append-only for a caller is
   enforced elsewhere: a separate table with its own account, or ScalarDL where tamper evidence is
   the requirement.
4. **People.** Operators read through roles; no person uses a service account. A break-glass
   superuser is the only standing superuser beyond what administration needs.
5. **Decide ABAC explicitly.** Adopt it when rows of one table need different readers and the
   project holds the Enterprise Premium Option and accepts a preview feature; record who accepted
   that. Otherwise state what enforces the row-level need instead: separate tables or namespaces
   with their own grants, or the application's own predicate with a test per rule. "The
   application filters" with no test is not an alternative.
6. **Model the tag from the question the business asks.** Levels for sensitivity that is ordered;
   compartments for need-to-know that is all-or-nothing; groups for organisation or geography
   that nests. Keep the level count small, and give level numbers gaps for a level added later.
7. **Tag every row.** Say whether the writing service sets the tag explicitly (preferred: the
   default row tag is the level alone) and load existing rows with explicit tags, then count rows
   whose tag is null: they are invisible, not public.
8. **Write access is declassification authority.** Give `READ_WRITE` on a compartment or group
   only to accounts trusted to lower a tag, and keep the operation out of the application's
   surface unless it is a designed feature.
9. **Do not treat a silent no-op as an authorization check.** Application code that updates a row
   under ABAC reads it first, or checks the affected state afterwards (D8).
10. **Names.** A user, role, policy, level, compartment or group named with a ScalarDB SQL keyword
    is a syntax error when applied (`INT`, `ROLES`, `USER`, `OIDC`, …). The checker refuses the common
    ones; applying the generated statements to a non-production cluster is the complete check.
11. **Credentials.** Passwords and tokens come from the secret store at apply time and at
    connection time. No design file, generated statement file or report holds one.

When end users are told apart by an OIDC token:

12. **One ScalarDB user per service; the end user is in the claim.** The service's user holds the
    privileges and the widest tag any caller of that service may have; each kind of caller gets a
    token profile whose claim narrows it. The user's tag is the ceiling, so it is designed as the
    union of the profiles and no wider.
13. **Whoever sets the claim holds the access.** The identity provider and its claim mapper are
    part of the access-control design: say what the claim is computed from and who can change
    that. The application forwards the token it received; it never builds or edits one.
14. **A token's lifetime is the revocation time.** Keep it short and state it beside the cache
    delay; a caller removed from a desk keeps that desk's rows until the token expires.
15. **Read-only is a privilege, not an empty write list.** A profile that must not write uses a
    ScalarDB user without `INSERT` and `UPDATE` (O:C10).
16. **Pass the token per request.** Use the per-thread holder or operation attributes on the CRUD
    API and ScalarDB SQL. A connection-bound token (a connection property, the PostgreSQL
    frontend) means one identity per connection: per-end-user sessions are opened per request and
    not pooled, and a pool is for the service's own identity and reconnects when its token expires.
17. **A transaction id is a bearer handle.** It does not leave the services, is not logged where
    others read, and is never accepted from an untrusted caller. On the separated-cluster pattern
    the Transaction Coordinator is reachable from the services only.
18. **Administration stays on passwords.** Superusers, migrations and the statements that create
    users and policies authenticate with `USERPASS`; their credentials come from the secret store.
19. **Test each profile, because login does not.** A claim that asks for too much passes
    authentication and fails at the first statement on the policy's table. Every profile has a
    case it is refused, run against a non-production cluster.

## 5. What the Checker Decides

`python3 tools/lib/scalardb_access_control.py <project> check` reads
`work/scalardb-access-control.json` and fails on: authentication or wire encryption off; a grant
ScalarDB would refuse; a role cycle; a non-administrative superuser; a service or analytics
account with schema privileges, a grant option or an admin option; a cross-service write with no
reason; an unclassified table; a row-level table with neither a policy nor a stated alternative;
ABAC adopted without the option, the preview acknowledgement, a tagging plan or valid names; a
missing bypass path (the backend database, superusers, the transaction id); a service account with no deny case; and any verification case whose
expected outcome the design does not produce. For a design with OIDC users it also fails on: a
superuser that authenticates with OIDC; an issuer that is not `https`; no audience, username
claim, claim source, token lifetime or way of passing the token; a claim wider than its user's
tag or malformed as the node would refuse it; an OIDC user with no token profile, or a profile
with no entry for a policy its user reaches; no control for the token issuer; a case on a policy's
table that names no token; and a token profile with no deny case. A verification case that names
a token is decided from the claim, as the node decides it. `sql` writes the statements in apply
order; `matrix` lists effective privileges; `claims` writes what the identity provider puts into
each profile's token; `properties` writes the node settings. The generated statements and claims
of `samples/scalardb-oidc-access-control/example-design.json` are applied to a cluster and all of
its cases hold there (O:I1 … O:I3).

It does not decide whether the classification is right, whether a cross-service reason is good,
or whether the controls named for a bypass path exist. Those are the review's.
