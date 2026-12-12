# The Access-Control Design File

`work/scalardb-access-control.json`, read by `tools/lib/scalardb_access_control.py`. A complete
example that the tool accepts and that is applied to a real cluster by the probes is
`samples/scalardb-access-control/example-design.json`.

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
    "revocation_delay": "how long a revoked privilege can be served, and what is done when that is too long"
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
     "auth_method": "optional, overrides auth.method",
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
  "bypass_paths": [
    {"id": "backend_database", "control": "…"},
    {"id": "superuser", "control": "…"}
  ],
  "verification": [
    {"id": "AC-001", "user": "…", "action": "SELECT | INSERT | UPDATE | DELETE | …",
     "on": "<namespace>.<table>", "row_tag": "for a table under a policy: LEVEL:COMP,…:GROUP,…",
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
- A password never appears in this file. The generated statements carry
  `'${<USER>_PASSWORD}'` placeholders.
