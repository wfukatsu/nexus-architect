---
description: |
  PostgreSQL-to-ScalarDB migration: schema extraction, analysis, stored procedure and trigger
  conversion to Java.
model: sonnet
---

Orchestrates the complete PostgreSQL to ScalarDB migration workflow through an interactive chat interface. Collects database connection parameters from the user via questions, updates the configuration file, then runs the analysis and migration skills.

---

## Execution Instructions

Follow these steps in order, without skipping any: each step produces what a later one reads — the plugin root, the configuration, the connection check, the extracted schema — and a step that fails stops the ones after it.

---

### STEP 0: Discover Plugin Installation Directory (PLUGIN_ROOT)

Run the following Bash command to get the plugin installation directory:

```bash
echo "${CLAUDE_PLUGIN_ROOT}"
```

(The braced form is the one every runtime resolves: Claude Code substitutes it, and the Omnigent
loader expands it to the checkout's absolute path before the skill is read.)

- If the output is a **non-empty path**, set `PLUGIN_ROOT` to that value.
- If the output is **empty** and this skill was opened from a checkout of the repository (Codex,
  or any runtime reading the files directly), `PLUGIN_ROOT` is that checkout's root — the
  directory holding `.claude-plugin/marketplace.json`.
- Otherwise run this fallback to locate the installed plugin:

```bash
find ~/.claude/plugins -name "plugin.json" -path "*/architect/*" 2>/dev/null | head -1 | xargs -I{} dirname {} | xargs -I{} dirname {}
```

Store the result as `PLUGIN_ROOT`. All subagent template paths in Steps 7–11 use this variable (e.g., `PLUGIN_ROOT/skills/common/subagents/postgresql/0-test-connection.md`).

---

### STEP 1: Read Current Configuration (or Detect First Run)

First, check the current configuration file without printing any secret value. Use Bash:

```bash
test -f .claude/configuration/databases.env && sed -E 's/^([A-Z_]*PASSWORD)=.*/\1=<redacted>/' .claude/configuration/databases.env || echo NOT_FOUND
```

Never read the file with the Read tool, and never print a `*_PASSWORD=` value. The masked output shows every key with its secret value replaced.

**Two possible outcomes:**

**A) File EXISTS** → Set `CONFIG_EXISTS = true`
- Note down the current PostgreSQL values (POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DATABASE, POSTGRES_USER, POSTGRES_PASSWORD_ENV (a variable name, never a value), POSTGRES_SCHEMA, POSTGRES_INCLUDE_PLPGSQL_SOURCE, OUTPUT_DIR)
- These will be shown in "Keep current" option descriptions
- If the masked output shows a literal `POSTGRES_PASSWORD=<redacted>` line, the file holds a plaintext password. Set `PASSWORD_LITERAL = true`: the password is not kept in the file and is migrated to an environment reference in Steps 3 and 5. Do not display or copy its value.

**B) File does not exist** → Set `CONFIG_EXISTS = false`
- Inform the user: "No existing configuration found. This appears to be a first-time setup — I'll collect all connection parameters from you."
- Ensure the configuration directory exists using Bash: `mkdir -p .claude/configuration`
- All parameters will need to be collected fresh (no "Keep current" option available)

---

### STEP 2: Collect Connection Parameters (Batch 1 of 2)

Build the questions based on CONFIG_EXISTS:

**If CONFIG_EXISTS = true:** Include "Keep current" options with actual values in descriptions (e.g., `"Keep current"` with description `"Keep: localhost"`).

**If CONFIG_EXISTS = false:** Replace "Keep current" options with additional useful defaults instead. Do not offer "Keep current", since there is nothing to keep.

Use the `AskUserQuestion` tool:

```json
{
  "questions": [
    {
      "question": "What is the PostgreSQL database host?",
      "header": "Host",
      "options": [
        {"label": "localhost", "description": "Database running on local machine"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_POSTGRES_HOST>"}
                      : {"label": "127.0.0.1", "description": "Loopback IP address"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the PostgreSQL port?",
      "header": "Port",
      "options": [
        {"label": "5432 (Default)", "description": "Standard PostgreSQL port"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_POSTGRES_PORT>"}
                      : {"label": "5433", "description": "Alternative PostgreSQL port"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the PostgreSQL database name to analyze?",
      "header": "Database",
      "options": [
        {"label": "postgres", "description": "Default PostgreSQL database"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_POSTGRES_DATABASE>"}
                      : {"label": "template1", "description": "PostgreSQL template database"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the PostgreSQL username?",
      "header": "Username",
      "options": [
        {"label": "postgres", "description": "Default PostgreSQL superuser"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_POSTGRES_USER>"}
                      : {"label": "admin", "description": "Common admin username"}
      ],
      "multiSelect": false
    }
  ]
}
```

**Note:** The pseudo-code `CONFIG_EXISTS ? ... : ...` means you must construct the actual JSON dynamically based on whether the config file existed. Replace `<CURRENT_*>` placeholders with actual values read from the file.

Save all responses. For "Keep current" responses, use the existing values from the config file. For "Other" responses, use the custom text the user typed.

---

### STEP 3: Collect Authentication & Options (Batch 2 of 2)

Use the `AskUserQuestion` tool, again adapting based on CONFIG_EXISTS:

```json
{
  "questions": [
    {
      "question": "Where does the PostgreSQL password come from? The password itself is never typed into this chat.",
      "header": "Password",
      "options": [
        {"label": "Environment variable (Recommended)", "description": "The password is exported in your shell; you give only the variable name"},
        {"label": "No password", "description": "Connect without a password (empty); only for databases that accept it"},
        CONFIG_EXISTS AND NOT PASSWORD_LITERAL ? {"label": "Keep current", "description": "Keep the variable name already configured: <CURRENT_POSTGRES_PASSWORD_ENV or 'no password'>"} : (omit)
      ],
      "multiSelect": false
    },
    {
      "question": "Which PostgreSQL schema to analyze?",
      "header": "Schema",
      "options": [
        {"label": "public (Default)", "description": "Default PostgreSQL schema"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_POSTGRES_SCHEMA or '(empty)'>"}
                      : {"label": "pg_catalog", "description": "PostgreSQL system catalog schema"}
      ],
      "multiSelect": false
    },
    {
      "question": "Include PL/pgSQL function and procedure source code in the report?",
      "header": "PL/pgSQL",
      "options": [
        {"label": "Yes (Recommended)", "description": "Include PL/pgSQL source code for migration analysis"},
        {"label": "No", "description": "Skip source code - faster analysis, smaller report"}
      ],
      "multiSelect": false
    },
    {
      "question": "Where should output files be saved? (Must be an absolute path)",
      "header": "Output Dir",
      "options": [
        {"label": "Default (.claude/output)", "description": "Use the project's .claude/output directory"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_OUTPUT_DIR>"}
                      : {"label": "Custom path", "description": "Select 'Other' to type a custom absolute path"}
      ],
      "multiSelect": false
    }
  ]
}
```

**Password variable.** Only if the answer is "Environment variable", ask one more question with `AskUserQuestion`:

```json
{
  "questions": [
    {
      "question": "What is the NAME of the environment variable that holds the PostgreSQL password? Type the name only (for example POSTGRES_PASSWORD), never the password.",
      "header": "Variable",
      "options": [
        {"label": "POSTGRES_PASSWORD (Recommended)", "description": "The default name; export POSTGRES_PASSWORD in the shell that starts Claude Code"},
        CONFIG_EXISTS AND NOT PASSWORD_LITERAL ? {"label": "Keep current", "description": "Keep the name: <CURRENT_POSTGRES_PASSWORD_ENV>"} : (omit)
      ],
      "multiSelect": false
    }
  ]
}
```

Then check the answer before using it:

- It must match `^[A-Za-z_][A-Za-z0-9_]*$`. If it does not, stop and ask again, saying only that a variable name is expected. Do not repeat, store or echo the rejected text.
- Check that the variable is set, without printing its value:

  ```bash
  printenv <NAME> >/dev/null && echo PASSWORD_VARIABLE_SET || echo PASSWORD_VARIABLE_NOT_SET
  ```

  If the result is `PASSWORD_VARIABLE_NOT_SET`, stop and tell the user to export `<NAME>` in the terminal that starts Claude Code (not in this chat), restart Claude Code, and run the command again.

Record `POSTGRES_PASSWORD_ENV` as the name ("Environment variable"), as empty ("No password"), or as the kept name ("Keep current").

**The password value never enters this conversation.** If the user types a password as an answer, do not repeat it, store it or pass it on; tell them to export it as a variable and give its name instead.

Save all responses.

---

### STEP 4: Map Responses to Configuration Values

Process the collected answers into configuration values using these rules:

| Parameter | Response Mapping |
|-----------|-----------------|
| **POSTGRES_HOST** | "localhost" -> `localhost`, "127.0.0.1" -> `127.0.0.1`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **POSTGRES_PORT** | "5432 (Default)" -> `5432`, "5433" -> `5433`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **POSTGRES_DATABASE** | "postgres" -> `postgres`, "template1" -> `template1`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **POSTGRES_USER** | "postgres" -> `postgres`, "admin" -> `admin`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **POSTGRES_PASSWORD_ENV** | "Environment variable" -> the variable name from the Password variable question, "No password" -> empty string, "Keep current" -> keep existing name. Never a password value |
| **POSTGRES_SCHEMA** | "public (Default)" -> `public`, "pg_catalog" -> `pg_catalog`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **POSTGRES_INCLUDE_PLPGSQL_SOURCE** | "Yes (Recommended)" -> `true`, "No" -> `false` |
| **OUTPUT_DIR** | "Default (.claude/output)" -> absolute path to project's `.claude/output` directory, "Keep current" -> keep existing, "Custom path" -> user must use "Other", "Other" -> user's typed value |

Also set: `ACTIVE_DATABASE=postgresql`

---

### STEP 5: Write or Update Configuration File

**If CONFIG_EXISTS = false (first run):**

Read `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/reference/databases-env-template.md` and use the **Write** tool to create `.claude/configuration/databases.env` from the template in it, with every `<...>` placeholder replaced by the collected value. The template is needed on this branch only — an existing file is edited, as described next.

**If CONFIG_EXISTS = true (updating existing):**

Use the **Edit** tool to update `.claude/configuration/databases.env` with the collected values:

1. Set `ACTIVE_DATABASE=postgresql`
2. Update `OUTPUT_DIR` if changed
3. Update all `POSTGRES_*` parameters with the mapped values from Step 4, including `POSTGRES_PASSWORD_ENV` (if the key is missing, add the line `POSTGRES_PASSWORD_ENV=<NAME>`)
4. Leave the MySQL and Oracle sections as they are — the file holds every database's configuration, and those belong to other migrations
5. If the masked view in Step 1 showed a literal `POSTGRES_PASSWORD=` line, delete that line without printing it:

   ```bash
   grep -v '^POSTGRES_PASSWORD=' .claude/configuration/databases.env > .claude/configuration/databases.env.tmp; test $? -le 1 && mv .claude/configuration/databases.env.tmp .claude/configuration/databases.env
   ```

   Then tell the user: the file held a plaintext password. If it was ever committed or shared, rotate that password.

**Git check (both branches).** Run `git check-ignore -q .claude/configuration/databases.env && echo IGNORED || echo NOT_IGNORED`. If the result is `NOT_IGNORED`, tell the user to add `.claude/configuration/` to `.gitignore`; do not edit `.gitignore` yourself.

**After writing/updating, display a confirmation summary to the user:**

```
Configuration <Created / Updated>:
  Host:      <value>
  Port:      <value>
  Database:  <value>
  User:      <value>
  Password:  from environment variable <POSTGRES_PASSWORD_ENV> (value not shown)
  Schema:    <value>
  PL/pgSQL:  <true/false>
  Output:    <path>
```

---

### STEP 6: Ensure Output Directory Exists

Use Bash to create the output directory if it doesn't exist:

```bash
mkdir -p <OUTPUT_DIR>
```

---

### STEP 7: Subagent 0 — Connection Test (Bash)

Spawn a **Bash** subagent using the `Agent` tool to test the PostgreSQL database connection. The test is the extractor's own connection test, so it goes through the same guarded connection as the extraction (no production host without `POSTGRES_ALLOW_PRODUCTION=true`, verified TLS off loopback, a read-only session).

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/0-test-connection.md`
2. Substitute the runtime variable `<PLUGIN_ROOT>`. The connection values are not substituted: the extractor reads them from `.claude/configuration/databases.env` (Step 5), and the password from the environment variable that file names
3. Call the Agent tool with `subagent_type: "Bash"`, `model: "sonnet"`, `description: "Test PostgreSQL connection"`, and the substituted prompt

**After the subagent completes:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S0_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S0_TOKENS`

**Check the subagent result:**
- If STATUS is **FAILURE** → Display the error to the user with resolution hints (`Refusing to connect` is a refusal made before any connection — a production host, or a remote host without `POSTGRES_SSL_ROOT_CERT` — and is not worked around with another client; otherwise check host/port/database name, verify credentials, check `pg_hba.conf` allows connections, ensure PostgreSQL server is running). **Stop here — do not proceed to Step 8, 9, or 10.**
- If STATUS is **SUCCESS** → Note the database product and version, then proceed to Step 8.

---

### STEP 8: Subagent 1 — Schema Extraction (Bash)

Spawn a **Bash** subagent using the `Agent` tool to run the Python extractor script.

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/1-extract-schema.md`
2. Substitute the runtime variables as documented in the template (replace `<INCLUDE_SOURCE_FLAG>` based on POSTGRES_INCLUDE_PLPGSQL_SOURCE from Step 4)
3. Call the Agent tool with `subagent_type: "Bash"`, `model: "sonnet"`, `description: "Extract PostgreSQL schema"`, and the substituted prompt

**After the subagent completes:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S1_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S1_TOKENS`

**Check the subagent result:**
- If STATUS is **FAILURE** → Display the error to the user with resolution hints (check host/port, verify credentials, ensure PostgreSQL server is running). **Stop here — do not proceed to Step 9 or Step 10.**
- If STATUS is **SUCCESS** → Note the OUTPUT_FILE path and proceed to Step 9.

---

### STEP 9: Subagent 2 — Schema Report Generation (general-purpose)

Spawn a **general-purpose** subagent using the `Agent` tool to generate the schema report from the extracted JSON.

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/2-generate-report.md`
2. Substitute the runtime variables as documented in the template (replace all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4)
3. Call the Agent tool with `subagent_type: "general-purpose"`, `model: "sonnet"`, `description: "Generate PostgreSQL schema report"`, and the substituted prompt

**After the subagent completes:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S2_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S2_TOKENS`

**Check the subagent result:**
- If STATUS is **FAILURE** → Display the error to the user. Note that `raw_schema_data.json` is still available for manual inspection. **Stop here — do not proceed to Step 10.**
- If STATUS is **SUCCESS** → Note the summary and proceed to Step 10.

---

### STEP 10: Subagents 3 & 4 — Migration Analysis + SP & Trigger Migration (Parallel)

**Both subagents run simultaneously** in a single message — send both `Agent` tool calls together in one response. They share the same inputs (`postgresql_schema_report.md` and `raw_schema_data.json`) and have no dependency on each other's output.

**Preparation:**
1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/3-migration-analysis.md`
   - Substitute all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4
2. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/4-sp-trigger-migration.md`
   - Substitute all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4

**Spawn both in one message:**
- Agent call A: `subagent_type: "general-purpose"`, `model: "sonnet"`, `description: "Generate PostgreSQL migration docs"`, substituted prompt from `3-migration-analysis.md`
- Agent call B: `subagent_type: "general-purpose"`, `model: "sonnet"`, `description: "Generate SP & trigger migration code"`, substituted prompt from `4-sp-trigger-migration.md`

**After both subagents complete:**
- From Subagent 3 result: extract `DURATION_SECONDS` → store as `S3_DURATION`; extract `total_tokens` from `<usage>` block → store as `S3_TOKENS`
- From Subagent 4 result: extract `DURATION_SECONDS` → store as `S4_DURATION`; extract `total_tokens` from `<usage>` block → store as `S4_TOKENS`
- Compute parallel wall-clock: `S34_WALL = max(S3_DURATION, S4_DURATION)`

**Error cascading rules:**
- Subagent 2 (Step 9) **failed** → **do not spawn either Subagent 3 or 4** (both need postgresql_schema_report.md)
- Subagent 3 **fails** while Subagent 4 **succeeds** → capture both results, report Subagent 3 error, proceed with Subagent 4 output
- Subagent 4 **fails** while Subagent 3 **succeeds** → capture both results, report Subagent 4 error, proceed with Subagent 3 output
- Both fail → display both errors; all prior outputs (schema report, raw JSON) remain on disk

**Check results and proceed to Step 11.**

---

### STEP 11: Display Final Summary with Metrics

Read `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/reference/final-summary.md` and display what it specifies: the combined results of all subagents, then the timing and token usage table. The file also says how the totals are computed. Display both for a partial run as well (see Error Handling).

---

### STEP 12: Point to the Application's SQL

This workflow moves the schema, the stored procedures and the triggers; it does not touch the SQL the
application itself sends. After the summary, tell the user in two sentences:

- The application's statements are decided one by one by `/architect:design-sql-migration --source=postgres`.
- Since ScalarDB 3.20 a PostgreSQL application can keep its SQL and its PostgreSQL driver and reach ScalarDB
  over the PostgreSQL wire protocol — the `postgres_sql` route, offered first for a PostgreSQL source. It is
  an access path, not PostgreSQL: no locks, no constraints beyond the primary key, byte-order text, and a
  list of refused statements (`rules/scalardb/scalardb-postgres-frontend-patterns.md` at the repository root).

Do not start that skill from here; the user decides whether to run it.

## Error Handling

- If AskUserQuestion fails or user cancels → stop execution and inform the user
- If configuration write/update fails → show error and do not proceed to subagents
- If **Subagent 0 fails** (API connection test error) → show error with resolution hints (check host/port/database, verify credentials, check `pg_hba.conf`, ensure PostgreSQL server is running), **STOP** (do not spawn Subagent 1, 2, 3, or 4)
- If **Subagent 1 fails** (DB connection/extraction error) → show error with resolution hints, **STOP** (do not spawn Subagent 2, 3, or 4)
- If **Subagent 2 fails** (report generation error) → show error, note that `raw_schema_data.json` is available on disk, **STOP** (do not spawn Subagent 3 or 4 — both need postgresql_schema_report.md)
- If **both Subagents 3 & 4 were spawned in parallel** and one or both fail:
  - Subagent 3 fails, Subagent 4 succeeds → report Subagent 3 error; display Subagent 4 output in summary
  - Subagent 4 fails, Subagent 3 succeeds → report Subagent 4 error; display Subagent 3 output in summary
  - Both fail → report both errors; note that schema report and raw JSON remain on disk
- Always include collected timing and token data in the Step 11 metrics table, even for partial runs (mark failed subagents as "FAILED" in the table)

Partial outputs are always preserved — if extraction succeeds but later steps fail, earlier output files remain on disk for manual inspection.

---

## Subagent Architecture

This command uses **5 subagents** — 3 sequential then 2 in parallel — to isolate heavy processing from the main conversation:

```
Step 7  ──► Subagent 0 (Bash)             Connection Test
Step 8  ──► Subagent 1 (Bash)             Schema Extraction
Step 9  ──► Subagent 2 (General-purpose)  Schema Report
              │
Step 10 ──► ─┼─► Subagent 3 (General-purpose)  Migration Analysis  ─┐
              └─► Subagent 4 (General-purpose)  SP & Trigger Migration ─┤ (parallel)
                                                                       │
Step 11 ◄──────────────────────────────────────────────────────────── ┘
        Display final summary + metrics table
```

| Subagent | Step | Type | Purpose | Returns |
|----------|------|------|---------|---------|
| 0 | 7 | Bash | POST to `test-postgres-connection` API to verify DB is reachable | SUCCESS/FAILURE + DB version + DURATION_SECONDS |
| 1 | 8 | Bash | Run `postgresql_db_extractor.py` | SUCCESS/FAILURE + file path + DURATION_SECONDS |
| 2 | 9 | General-purpose | Generate `postgresql_schema_report.md` from JSON + template | Executive summary + DURATION_SECONDS |
| 3 | 10 ┐ | General-purpose | Generate migration analysis + steps from schema report + reference docs | Complexity score + findings + DURATION_SECONDS |
| 4 | 10 ┘ | General-purpose | Generate Java code from PL/pgSQL + SP & trigger migration report | Files generated + complexity + DURATION_SECONDS |

**Parallelism:** Subagents 3 and 4 are spawned simultaneously in Step 10 (single message, two Agent calls). Both read from `postgresql_schema_report.md` and `raw_schema_data.json`; neither depends on the other.

**Metrics tracking:** After each Agent call, extract `total_tokens` and `duration_ms` from the `<usage>` block in the result, and `DURATION_SECONDS` from the subagent's self-reported output. Use these to populate the Step 11 summary table.

The SKILL.md files are **read directly by subagents** as instruction documents (the Skill tool is not invoked).

---

## Related Files

- **Subagent Prompts**: `${PLUGIN_ROOT}/skills/common/subagents/postgresql/` (5 prompt templates)
- **Analysis Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/analyze-postgresql-schema/SKILL.md`
- **Report Template**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/analyze-postgresql-schema/analyze-postgresql-dbms_report.md`
- **Extractor Script**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/analyze-postgresql-schema/scripts/postgresql_db_extractor.py`
- **Migration Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-to-scalardb/SKILL.md`
- **Migration Templates**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-to-scalardb/templates/`
- **ScalarDB Reference**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-to-scalardb/reference/scalardb_reference.md`
- **SP & Trigger Migration Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-sp-trigger-to-scalardb/SKILL.md`
- **SP & Trigger Migration Reference**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-sp-trigger-to-scalardb/reference/migration-strategy-guide-sp-triggers-to-scalardb.md`
- **SP & Trigger Migration Template**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/migrate-postgresql-sp-trigger-to-scalardb/templates/scalardb_sp_migration_report.md`
- **Configuration template** (Step 5, first run): `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/reference/databases-env-template.md`
- **Final summary format** (Step 11): `${PLUGIN_ROOT}/skills/architect/migration/migrate-postgresql/reference/final-summary.md`
- **Config**: `.claude/configuration/databases.env`
