# Narrowing Data per End User with OIDC on ScalarDB Cluster

How to let an OIDC access token decide which rows a request reads and writes in ScalarDB Cluster,
with its users, roles and privileges (RBAC) and its attribute-based access control (ABAC). Every
statement, setting and code fragment here was run by `samples/scalardb-oidc-access-control/`
against ScalarDB Cluster 3.20.2 and Keycloak 26.2; a probe id such as C4 points at the claim that
asserts it, and the results are under `docs/scalardb-access-control-verification/`. The design
rules are `rules/scalardb/scalardb-access-control.md`; `/architect:design-scalardb-access-control` applies
them.

日本語: [scalardb-oidc-access-control_ja.md](scalardb-oidc-access-control_ja.md).

## The Model in One Picture

```mermaid
flowchart LR
    U[End user] -->|signs in| IDP[Identity provider]
    IDP -->|access token: user name claim + scalardb_abac claim| APP[Service]
    APP -->|forwards the token per request| SDB[ScalarDB Cluster node]
    SDB -->|1. validates the token against the issuer's keys| SDB
    SDB -->|2. privileges of the ScalarDB user| SDB
    SDB -->|3. ABAC tag = the claim, inside the user's tag| DB[(Backend database)]
```

- **One ScalarDB user per service.** It holds the table privileges and the widest ABAC tag any
  caller of that service may have.
- **The end user is in the token.** The token's `scalardb_abac` claim replaces the user's tag for
  that request: it can narrow it and never widen it (C1 … C4).
- **The identity provider decides the claim.** The service forwards the token it received.

Editions: authentication and authorization need Enterprise Standard or Premium; ABAC is an
Enterprise Premium Option and a preview feature. Confirm both in the knowledge bundle before a
design depends on them.

## 1. Identity Provider

The node accepts a JWT access token (RFC 9068) from one trusted issuer. With Keycloak:

| Setting | Value |
|---------|-------|
| Client attribute `access.token.header.type.rfc9068` | `true`: the token's `typ` header is `at+jwt`. A plain `JWT` type is refused (A5) |
| Audience mapper | adds the audience the node expects, `scalardb` by default (A2) |
| A claim for the user name, here `scalardb_username` | the ScalarDB user the token maps to, the service's user |
| A claim `scalardb_abac`, JSON | what this caller may read and write, per policy |
| Access-token lifetime | minutes. Nothing withdraws an issued token before it expires (A10) |

The `scalardb_abac` claim:

```json
{
  "policies": {
    "ticket_policy": {
      "level": {"max": "STD"},
      "compartments": {"read": [], "write": []},
      "groups": {"read": ["EMEA"], "write": ["EMEA"]}
    }
  }
}
```

- `level.max` is required. A compartment or group that is not listed is not held (C3).
- `write` lies inside `read` (C5). A group reaches its child groups, not its parent (C2).
- A row inserted without a data tag gets the claim's level with its `write` lists (C9).
- **Empty `write` lists do not make the token read-only**: an insert succeeds and the row carries
  the level alone (C10). A caller that must not write maps to a ScalarDB user without `INSERT`.

`python3 tools/lib/scalardb_access_control.py <project> claims` writes this claim for every token
profile of a design; `samples/scalardb-oidc-access-control/keycloak/make_realm.py` shows the
mappers as a realm import.

## 2. ScalarDB Cluster Nodes

```properties
scalar.db.cluster.auth.enabled=true
scalar.db.cluster.abac.enabled=true

scalar.db.cluster.auth.oidc.trusted_issuers=https://idp.example.com/realms/helpdesk
scalar.db.cluster.auth.oidc.audience.name=scalardb
scalar.db.cluster.auth.oidc.username.claim_name=scalardb_username
# The scalardb_abac claim narrows each request. A token without the claim is then refused (A11).
scalar.db.cluster.auth.oidc.abac.enabled=true
```

The issuer must be reachable from the nodes: they fetch its discovery document and signing keys.
Wire encryption is required wherever authentication is on; the probes ran without it on a local
network only. `tools/lib/scalardb_access_control.py <project> properties` writes these lines from
a design.

## 3. Users, Privileges and the Policy

As a superuser, with ScalarDB SQL. A superuser authenticates with a password: it cannot use OIDC
(A6), so administration and migrations stay on `USERPASS`.

```sql
CREATE USER helpdesk_api AUTH_METHOD OIDC;
CREATE USER helpdesk_reports WITH PASSWORD '<from the secret store>';
-- Both methods for one user:
-- CREATE USER <name> WITH PASSWORD '<…>' AUTH_METHOD USERPASS, OIDC;

GRANT SELECT, INSERT, UPDATE ON helpdesk.tickets TO helpdesk_api;

CREATE ABAC_POLICY ticket_policy WITH DATA_TAG_COLUMN ticket_tag;
CREATE ABAC_LEVEL STD WITH LONG_NAME STANDARD AND LEVEL_NUMBER 10 IN POLICY ticket_policy;
CREATE ABAC_LEVEL SENS WITH LONG_NAME SENSITIVE AND LEVEL_NUMBER 20 IN POLICY ticket_policy;
CREATE ABAC_COMPARTMENT PAY WITH LONG_NAME PAYMENT IN POLICY ticket_policy;
CREATE ABAC_GROUP EMEA WITH LONG_NAME EMEA_DESK IN POLICY ticket_policy;
CREATE ABAC_GROUP DE WITH LONG_NAME GERMANY_DESK AND PARENT_GROUP EMEA IN POLICY ticket_policy;
CREATE ABAC_GROUP AMER WITH LONG_NAME AMERICAS_DESK IN POLICY ticket_policy;
CREATE ABAC_TABLE_POLICY ticket_policy_t1 USING POLICY ticket_policy AND TABLE helpdesk.tickets;

-- The service user's tag is the ceiling: the union of what its callers may hold.
SET ABAC_LEVEL SENS AND ROW_LEVEL STD FOR USER helpdesk_api IN POLICY ticket_policy;
ADD ABAC_COMPARTMENT PAY TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
ADD ABAC_GROUP EMEA TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
ADD ABAC_GROUP AMER TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
```

Generate these from the design (`scalardb_access_control.py <project> sql`) instead of writing them
by hand; the statements above are that output for
`samples/scalardb-oidc-access-control/example-design.json`, and probe I1 applies them. `OIDC` and
`USERPASS` are keywords: a namespace or user named `oidc` is a syntax error.

## 4. Application Code

Every client sets `scalar.db.cluster.auth.enabled=true` and the OIDC authentication type. No user
name and no password are configured.

### CRUD API: the token per call (D1 … D4)

```java
Properties p = new Properties();
p.setProperty("scalar.db.transaction_manager", "cluster");
p.setProperty("scalar.db.contact_points", "indirect:<host>");
p.setProperty("scalar.db.cluster.auth.enabled", "true");
p.setProperty("scalar.db.cluster.client.auth.type", "oidc_jwt");
DistributedTransactionManager manager = TransactionFactory.create(p).getTransactionManager();

// One manager for the service; the caller's token for the duration of one unit of work.
List<Result> rows = OidcJwtAccessTokenHolder.executeWithToken(accessToken, () -> {
  DistributedTransaction tx = manager.begin();
  List<Result> found = tx.scan(Scan.newBuilder().namespace("helpdesk").table("tickets").all().build());
  tx.commit();
  return found;
});
```

The holder is per thread (D2) and cannot be nested (D3); a call outside it fails in the client
before anything is sent. Where a thread-bound holder does not fit (reactive code, a thread hop),
pass the token as attributes instead:

```java
Map<String, String> attributes = new HashMap<>();
AuthOperationAttributes.setOidcJwt(attributes, accessToken);
DistributedTransaction tx = manager.begin(attributes);
```

### ScalarDB SQL (D5)

```java
// jdbc:scalardb:?...&scalar.db.cluster.auth.enabled=true&scalar.db.sql.cluster_mode.auth.type=oidc_jwt
OidcJwtAccessTokenHolder.executeWithToken(accessToken, () -> statement.executeQuery("SELECT id FROM helpdesk.tickets"));
```

or per statement, `… WITH 'auth-type' = 'oidc_jwt' AND 'auth-oidc-jwt-access-token' = '<token>'`,
or fixed for the connection with `scalar.db.sql.cluster_mode.auth.oidc_jwt.access_token`.

### PostgreSQL frontend: Spring Data JPA, Spring Data JDBC, MyBatis (E, G)

The token is the password. The user name is ignored (E3).

```java
Properties p = new Properties();
p.setProperty("user", "helpdesk_api");
p.setProperty("password", accessToken);
Connection session = DriverManager.getConnection("jdbc:postgresql://<host>:5432/<database>", p);
```

The token is fixed for the session, and the session is refused once the token expires (E6). So:

| Need | How |
|------|-----|
| The service's own identity, pooled | A pool whose password is the service's password, or its own token with the pool's maximum lifetime below the token's |
| Rows per end user | A session per request with that request's token, not pooled. `ProbeApplication.CredentialDataSource` in the sample is a data source that does this, and JPA, Spring Data JDBC and MyBatis run on it unchanged (G4 … G6) |
| Both pooling and per-user rows | The CRUD API or ScalarDB SQL, which take the token per operation |

### Transactions that span services (F, H)

Each service is its own ScalarDB user and passes its own token or password; branches of different
users commit as one Microservice Transaction (F1, F6 … F8). A branch refused by a privilege or by
the claim fails alone, and rolling back leaves no row (F2, F3). On separated clusters each cluster
has its own users, and a branch is authorized by the cluster it runs on (H1 … H4).

## 5. What to Design Around

| Behaviour | Probe | What to do |
|-----------|-------|------------|
| Every refused token gives the same `DB-AUTH-10006` (`28P01` through the frontend) | A2 … A7, E4 | Diagnose with the node's log and the token's content, not the error |
| A claim wider than the user's tag passes authentication and fails at the first statement on the policy's table | C4, C6, E5 | Test every token profile against a non-production cluster; login proves nothing about the claim |
| The claim is evaluated per operation; a transaction begun under a narrow token reads more once a wider token is supplied | D6 | One token for one unit of work; never switch tokens inside a transaction |
| A transaction is not bound to its user: with the transaction id another authenticated user works in it, commits it or rolls it back | D7, F4, F5 | The id stays between the services that take part; never accept one from outside |
| The Transaction Coordinator accepts `begin`, `commit` and `rollback` with a string that is not a token | H5 | Only the services reach the Coordinator on the network |
| An issued token works until it expires, also on open connections | A10, E6 | The token lifetime is the revocation time; keep it short |
| Empty write lists still insert | C10 | Read-only callers map to a user without write privileges |
| `UPDATE` of a row outside the claim succeeds and changes nothing (0 rows through the frontend) | C8, E8, G6 | Read before writing, or check the affected count |
| A narrowed token still lists the user's full tag | B3 | Tag names are not confidential from callers |
| A superuser cannot use OIDC and passes every policy | A6 | Administration stays on passwords from the secret store |
| A connection to the backend database reads every row | — | Outside this page: `docs/scalardb-access-control-verification.md` |

## 6. From a Design to a Verified Cluster

1. Write `work/scalardb-access-control.json` with `auth.oidc` and one `token_profiles` entry per
   kind of caller (`skills/architect/design/design-scalardb-access-control/reference/design-schema.md`).
2. `scalardb_access_control.py <project> check` refuses a claim the node would refuse, an OIDC
   user without a profile, a profile without a case it is denied, and a case whose expected
   outcome the claim does not produce.
3. `sql`, `claims` and `properties` write the statements, the token claims and the node settings.
4. Apply them to a non-production cluster and run the design's verification cases with real
   tokens. `GeneratedDesignIT` (I1 … I3) does exactly this for the example design: 16 cases, each
   giving on the cluster the outcome the checker computed.

## Not Measured

Wire encryption (off in the probes; required in production); more than one node; signing-key
rotation and the JWKS caches; `scalar.db.cluster.auth.oidc.abac.enabled=false`; an identity
provider other than Keycloak; refresh-token flows; performance. Results name the versions they
were run on; after a ScalarDB bump, run the sample again:

```bash
cd samples/scalardb-oidc-access-control
SCALARDB_VERSION=<version> op run --env-file license.env -- ./run.sh
```
