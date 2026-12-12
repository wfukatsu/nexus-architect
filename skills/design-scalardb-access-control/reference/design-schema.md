# The Access-Control Design File

`work/scalardb-access-control.json`, read by `tools/lib/scalardb_access_control.py`. A complete
example that the tool accepts and that is applied to a real cluster by the probes is
`samples/scalardb-access-control/example-design.json`; the same for a design whose callers arrive
with OIDC tokens is `samples/scalardb-oidc-access-control/example-design.json`.

```json
{
  "schema_version": 1,
  "scalardb_version": "3.20.2",
  "edition": "enterprise-standard | enterprise-premium",
  "abac_option": false,
  "auth": {
    "enabled": true,
    "method": "USERPASS | OIDC",
    "wire_encryption": true,
    "cache_expiration_time_millis": 60000,
    "initial_admin_handling": "what happens to the initial admin account and its password",
    "revocation_delay": "how long a revoked privilege can be served, and what is done when that is too long",
    "oidc": {
      "issuer": "https://<identity provider's issuer URL>",
      "audience": "scalardb",
      "username_claim": "the claim whose value is the ScalarDB user name",
      "abac_claims": true,
      "token_lifetime_seconds": 300,
      "token_passing": "holder | operation_attributes | connection_property | postgres_password",
      "claim_source": "what the provider computes the claims from, and who can change that"
    }
  },
  "tables": [
    {"name": "<namespace>.<table>", "classification": "…", "owner_service": "…",
     "row_level": false, "row_level_alternative": "only when row_level is true and ABAC is not adopted"}
  ],
  "roles": [
    {"name": "…", "member_of": ["<role whose privileges this role also holds>"],
     "grants": [{"on": "<namespace>.<table> | namespace:<namespace>",
                 "privileges": ["SELECT", "INSERT", "UPDATE"], "grant_option": false}]}
  ],
  "users": [
    {"name": "…", "kind": "service | operator | analytics | migration | administrator | break_glass",
     "service": "for kind service", "superuser": false, "purpose": "…",
     "auth_method": "optional, overrides auth.method: USERPASS, OIDC, or [\"USERPASS\", \"OIDC\"]",
     "roles": [{"name": "…", "admin_option": false}],
     "grants": [],
     "cross_service": {"<namespace>.<table>": "why this service reaches another service's table"}}
  ],
  "abac": {
    "decision": "adopt | not_needed | rejected",
    "reason": "…",
    "preview_acknowledged": true,
    "policies": [
      {"name": "…", "data_tag_column": "…",
       "levels": [{"short": "…", "long": "…", "number": 10}],
       "compartments": [{"short": "…", "long": "…"}],
       "groups": [{"short": "…", "long": "…", "parent": "optional"}],
       "applies_to": [{"table": "<namespace>.<table>"}, {"namespace": "<namespace>"}],
       "user_tags": [
         {"user": "…", "level": "…", "default_level": "optional", "row_level": "optional",
          "compartments": [{"name": "…", "access": "READ_WRITE | READ_ONLY", "row": false}],
          "groups": [{"name": "…", "access": "READ_WRITE | READ_ONLY", "row": false}]}
       ],
       "tagging": {"who_sets": "…", "initial_load": "…", "declassification": "…"}}
    ]
  },
  "token_profiles": [
    {"name": "…", "user": "<a user that authenticates with OIDC>", "issued_to": "which callers receive this token",
     "claims": {"<policy>": {
       "level": {"max": "…", "default": "optional", "row": "optional"},
       "compartments": {"read": ["…"], "write": ["…"]},
       "groups": {"read": ["…"], "write": ["…"]}}}}
  ],
  "bypass_paths": [
    {"id": "backend_database", "control": "…"},
    {"id": "superuser", "control": "…"},
    {"id": "transaction_id", "control": "…"},
    {"id": "token_issuer", "control": "when a user authenticates with OIDC"}
  ],
  "verification": [
    {"id": "AC-001", "user": "…", "action": "SELECT | INSERT | UPDATE | DELETE | …",
     "on": "<namespace>.<table>", "row_tag": "for a table under a policy: LEVEL:COMP,…:GROUP,…",
     "token": "optional: the token profile the request arrives with",
     "expect": "allow | deny"}
  ]
}
```

Notes:

- `member_of` reads "this role also holds the privileges of": `order_writer` with
  `member_of: ["order_reader"]` becomes `GRANT ROLE order_reader TO ROLE order_writer`.
- `privileges` on one object for one grantee: `INSERT` and `UPDATE` together, and `SELECT` with any
  write. ScalarDB refuses anything else.
- `row: true` on a compartment or group puts it in the user's default and row tags
  (`AND DEFAULT AND ROW`); it needs `READ_WRITE`.
- A verification case with `action: INSERT` and a `row_tag` asks whether the user may insert a row
  with that explicit tag. `SELECT`, `UPDATE` and `DELETE` ask about an existing row with that tag.
- `not_needed`: no table is `row_level`. `rejected`: a table is `row_level` and ABAC is not used;
  each such table then carries `row_level_alternative`.
- `auth.oidc` and `token_profiles` are for designs in which a user authenticates with OIDC; a
  design without one omits both. A superuser's method is `USERPASS`.
- A `claims` entry is the token's `scalardb_abac` claim for that policy, as the node reads it:
  `level.max` is required; a compartment or group that is not listed is not held; `write` lies
  inside `read`. It must lie inside the user's own tag, which is therefore the union of the user's
  profiles. `compartments` and `groups` also take `default_read`, `default_write` and `row`.
- A verification case with `token` is decided from that profile's claim instead of the user's tag.
  With `abac_claims` on, a case on a policy's table for a user who has no password names a token.
- `token_passing`: `holder` is the per-thread `OidcJwtAccessTokenHolder`; `operation_attributes`
  the attributes on `begin` or on a SQL statement; `connection_property` a token fixed in the
  client configuration; `postgres_password` a token given as the password to the PostgreSQL
  frontend. The last two fix one identity for the connection's life.
- A password or token never appears in this file. The generated statements carry
  `'${<USER>_PASSWORD}'` placeholders; `claims` carries no secret.
