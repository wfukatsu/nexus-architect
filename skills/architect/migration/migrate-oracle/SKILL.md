---
description: |
  Oracle-to-ScalarDB migration: schema extraction, analysis, AQ integration, stored procedure and
  trigger conversion to Java.
model: sonnet
---

Orchestrates the complete Oracle to ScalarDB migration workflow through an interactive chat interface. Collects database connection parameters from the user via questions, updates the configuration file, then runs the analysis and migration skills.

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

Store the result as `PLUGIN_ROOT`. All subagent template paths in Steps 7–12 use this variable (e.g., `PLUGIN_ROOT/skills/common/subagents/oracle/0-test-connection.md`).

---

### STEP 1: Read Current Configuration (or Detect First Run)

First, check the current configuration file without printing any secret value. Use Bash:

```bash
test -f .claude/configuration/databases.env && sed -E 's/^([A-Z_]*PASSWORD)=.*/\1=<redacted>/' .claude/configuration/databases.env || echo NOT_FOUND
```

Never read the file with the Read tool, and never print a `*_PASSWORD=` value. The masked output shows every key with its secret value replaced.

**Two possible outcomes:**

**A) File EXISTS** → Set `CONFIG_EXISTS = true`
- Note down the current Oracle values (ORACLE_HOST, ORACLE_PORT, ORACLE_SERVICE, ORACLE_USER, ORACLE_PASSWORD_ENV (a variable name, never a value), ORACLE_SCHEMA, OUTPUT_DIR, ORACLE_INCLUDE_PLSQL_SOURCE)
- These will be shown in "Keep current" option descriptions
- If the masked output shows a literal `ORACLE_PASSWORD=<redacted>` line, the file holds a plaintext password. Set `PASSWORD_LITERAL = true`: the password is not kept in the file and is migrated to an environment reference in Steps 3 and 5. Do not display or copy its value.

**B) File does not exist** → Set `CONFIG_EXISTS = false`
- Inform the user: "No existing configuration found. This appears to be a first-time setup — I'll collect all connection parameters from you."
- Ensure the configuration directory exists using Bash: `mkdir -p .claude/configuration`
- All parameters will need to be collected fresh (no "Keep current" option available)

---

### STEP 2: Collect Connection Parameters (Batch 1 of 2)

Build the questions based on CONFIG_EXISTS:

**If CONFIG_EXISTS = true:** Include "Keep current" options with actual values in descriptions (e.g., `"Keep current"` with description `"Keep: 98.130.78.220"`).

**If CONFIG_EXISTS = false:** Replace "Keep current" options with additional useful defaults instead. Do not offer "Keep current", since there is nothing to keep.

Use the `AskUserQuestion` tool:

```json
{
  "questions": [
    {
      "question": "What is the Oracle database host?",
      "header": "Host",
      "options": [
        {"label": "localhost", "description": "Database running on local machine"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_ORACLE_HOST>"}
                      : {"label": "127.0.0.1", "description": "Loopback IP address"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the Oracle listener port?",
      "header": "Port",
      "options": [
        {"label": "1521 (Default)", "description": "Standard Oracle listener port"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_ORACLE_PORT>"}
                      : {"label": "1522", "description": "Alternative Oracle port"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the Oracle service name or SID?",
      "header": "Service",
      "options": [
        {"label": "ORCL", "description": "Default Oracle service name"},
        {"label": "FREEPDB1", "description": "Oracle Free/XE pluggable database"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_ORACLE_SERVICE>"}
                      : {"label": "XE", "description": "Oracle Express Edition"}
      ],
      "multiSelect": false
    },
    {
      "question": "What is the Oracle database username?",
      "header": "Username",
      "options": [
        {"label": "HR", "description": "Human Resources sample schema"},
        {"label": "SYSTEM", "description": "Oracle system administrator"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_ORACLE_USER>"}
                      : {"label": "ADMIN", "description": "Common admin username"}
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
      "question": "Where does the Oracle password come from? The password itself is never typed into this chat.",
      "header": "Password",
      "options": [
        {"label": "Environment variable (Recommended)", "description": "The password is exported in your shell; you give only the variable name"},
        {"label": "No password", "description": "Connect without a password (empty); only for databases that accept it"},
        CONFIG_EXISTS AND NOT PASSWORD_LITERAL ? {"label": "Keep current", "description": "Keep the variable name already configured: <CURRENT_ORACLE_PASSWORD_ENV or 'no password'>"} : (omit)
      ],
      "multiSelect": false
    },
    {
      "question": "Which Oracle schema to analyze? (Leave empty for connected user's default schema)",
      "header": "Schema",
      "options": [
        {"label": "Use default", "description": "Use connected user's own schema (leave ORACLE_SCHEMA empty)"},
        CONFIG_EXISTS ? {"label": "Keep current", "description": "Keep: <CURRENT_ORACLE_SCHEMA or '(empty)'>"}
                      : {"label": "HR", "description": "Human Resources sample schema"}
      ],
      "multiSelect": false
    },
    {
      "question": "Include PL/SQL source code in the analysis report?",
      "header": "PL/SQL",
      "options": [
        {"label": "No (Recommended)", "description": "Skip PL/SQL source code - faster, smaller report"},
        {"label": "Yes", "description": "Include full PL/SQL source code in the report"}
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
      "question": "What is the NAME of the environment variable that holds the Oracle password? Type the name only (for example ORACLE_PASSWORD), never the password.",
      "header": "Variable",
      "options": [
        {"label": "ORACLE_PASSWORD (Recommended)", "description": "The default name; export ORACLE_PASSWORD in the shell that starts Claude Code"},
        CONFIG_EXISTS AND NOT PASSWORD_LITERAL ? {"label": "Keep current", "description": "Keep the name: <CURRENT_ORACLE_PASSWORD_ENV>"} : (omit)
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

Record `ORACLE_PASSWORD_ENV` as the name ("Environment variable"), as empty ("No password"), or as the kept name ("Keep current").

**The password value never enters this conversation.** If the user types a password as an answer, do not repeat it, store it or pass it on; tell them to export it as a variable and give its name instead.

Save all responses.

---

### STEP 4: Map Responses to Configuration Values

Process the collected answers into configuration values using these rules:

| Parameter | Response Mapping |
|-----------|-----------------|
| **ORACLE_HOST** | "localhost" -> `localhost`, "127.0.0.1" -> `127.0.0.1`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **ORACLE_PORT** | "1521 (Default)" -> `1521`, "1522" -> `1522`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **ORACLE_SERVICE** | "ORCL" -> `ORCL`, "FREEPDB1" -> `FREEPDB1`, "XE" -> `XE`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **ORACLE_USER** | "HR" -> `HR`, "SYSTEM" -> `SYSTEM`, "ADMIN" -> `ADMIN`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **ORACLE_PASSWORD_ENV** | "Environment variable" -> the variable name from the Password variable question, "No password" -> empty string, "Keep current" -> keep existing name. Never a password value |
| **ORACLE_SCHEMA** | "Use default" -> empty string, "HR" -> `HR`, "Keep current" -> keep existing, "Other" -> user's typed value |
| **ORACLE_INCLUDE_PLSQL_SOURCE** | "No (Recommended)" -> `false`, "Yes" -> `true` |
| **OUTPUT_DIR** | "Default (.claude/output)" -> absolute path to project's `.claude/output` directory, "Keep current" -> keep existing, "Custom path" -> user must use "Other", "Other" -> user's typed value |

Also set: `ACTIVE_DATABASE=oracle`

---

### STEP 5: Write or Update Configuration File

**If CONFIG_EXISTS = false (first run):**

Read `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/reference/databases-env-template.md` and use the **Write** tool to create `.claude/configuration/databases.env` from the template in it, with every `<...>` placeholder replaced by the collected value. The template is needed on this branch only — an existing file is edited, as described next.

**If CONFIG_EXISTS = true (updating existing):**

Use the **Edit** tool to update `.claude/configuration/databases.env` with the collected values:

1. Set `ACTIVE_DATABASE=oracle`
2. Update `OUTPUT_DIR` if changed
3. Update all `ORACLE_*` parameters with the mapped values from Step 4, including `ORACLE_PASSWORD_ENV` (if the key is missing, add the line `ORACLE_PASSWORD_ENV=<NAME>`)
4. Leave the PostgreSQL and MySQL sections as they are — the file holds every database's configuration, and those belong to other migrations
5. If the masked view in Step 1 showed a literal `ORACLE_PASSWORD=` line, delete that line without printing it:

   ```bash
   grep -v '^ORACLE_PASSWORD=' .claude/configuration/databases.env > .claude/configuration/databases.env.tmp; test $? -le 1 && mv .claude/configuration/databases.env.tmp .claude/configuration/databases.env
   ```

   Then tell the user: the file held a plaintext password. If it was ever committed or shared, rotate that password.

**Git check (both branches).** Run `git check-ignore -q .claude/configuration/databases.env && echo IGNORED || echo NOT_IGNORED`. If the result is `NOT_IGNORED`, tell the user to add `.claude/configuration/` to `.gitignore`; do not edit `.gitignore` yourself.

**After writing/updating, display a confirmation summary to the user:**

```
Configuration <Created / Updated>:
  Host:     <value>
  Port:     <value>
  Service:  <value>
  User:     <value>
  Password:  from environment variable <ORACLE_PASSWORD_ENV> (value not shown)
  Schema:   <value or "default (connected user)">
  PL/SQL:   <true/false>
  Output:   <path>
```

---

### STEP 6: Ensure Output Directory Exists

Use Bash to create the output directory if it doesn't exist:

```bash
mkdir -p <OUTPUT_DIR>
```

---

### STEP 7: Subagent 0 — Connection Test (Bash)

Spawn a **Bash** subagent using the `Agent` tool to test the database connection before running the heavy extraction process. The test is the extractor's own connection test, so it goes through the same guarded connection as the extraction (no production host without `ORACLE_ALLOW_PRODUCTION=true`, TCPS off loopback, a read-only transaction).

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/0-test-connection.md`
2. Substitute the runtime variables: `<PLUGIN_ROOT>` and `<OUTPUT_DIR>`. The connection values are not substituted: the extractor reads them from `.claude/configuration/databases.env` (Step 5), and the password from the environment variable that file names
3. Call the Agent tool with `subagent_type: "Bash"`, `model: "sonnet"`, `description: "Test Oracle DB connection"`, and the substituted prompt

**Check the subagent result:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S0_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S0_TOKENS`
- If STATUS is **SUCCESS** → Display the Oracle version banner to the user. Proceed to Step 8.
- If STATUS is **FAILURE** → Display the error message with the appropriate resolution hint and **Stop here — do not proceed to Step 8 or any later step.**
  - `ORA-12541` → Oracle listener not running or wrong host/port
  - `ORA-12514` → Wrong service name or SID
  - `ORA-01017` → Wrong username or password
  - `oracledb is not installed` → `pip install oracledb` (python-oracledb, thin mode; no Oracle client is needed)
  - `Refusing to connect` → the host is recognised as production (`ORACLE_ALLOW_PRODUCTION=true` only after the database owner agreed); do not work around a refusal with another client
  - a TLS or `DPY-` handshake error on a remote host → the listener does not offer TCPS, or its certificate is not trusted: set `ORACLE_WALLET_LOCATION`. A plaintext connection is made to loopback only

---

### STEP 8: Subagent 1 — Schema Extraction (Bash)

Spawn a **Bash** subagent using the `Agent` tool to run the Python extractor script.

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/1-extract-schema.md`
2. Substitute the runtime variables as documented in the template (replace `<INCLUDE_SOURCE_FLAG>` based on ORACLE_INCLUDE_PLSQL_SOURCE from Step 4)
3. Call the Agent tool with `subagent_type: "Bash"`, `model: "sonnet"`, `description: "Extract Oracle schema"`, and the substituted prompt

**Check the subagent result:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S1_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S1_TOKENS`
- If STATUS is **FAILURE** → Display the error to the user with resolution hints (check host/port/service, verify credentials, ensure Oracle listener is running). **Stop here — do not proceed to Step 9 or Step 10.**
- If STATUS is **SUCCESS** → Note the OUTPUT_FILE path and proceed to Step 9.

---

### STEP 9: Subagent 2 — Schema Report Generation (general-purpose)

Spawn a **general-purpose** subagent using the `Agent` tool to generate the schema report from the extracted JSON.

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/2-generate-report.md`
2. Substitute the runtime variables as documented in the template (replace all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4)
3. Call the Agent tool with `subagent_type: "general-purpose"`, `model: "sonnet"`, `description: "Generate Oracle schema report"`, and the substituted prompt

**Check the subagent result:**
- Extract `DURATION_SECONDS` from the subagent's response → store as `S2_DURATION`
- Extract `total_tokens` from the `<usage>` block in the Agent result (if present) → store as `S2_TOKENS`
- If STATUS is **FAILURE** → Display the error to the user. Note that `raw_schema_data.json` is still available for manual inspection. **Stop here — do not proceed to Step 10.**
- If STATUS is **SUCCESS** → Note the summary and proceed to Step 10.

---

### STEP 10: Subagents 3, 4, 5 — Parallel Execution (general-purpose × 3)

Subagents 3, 4, and 5 all depend only on the outputs of Subagent 2 (`oracle_schema_report.md` + `raw_schema_data.json`). They have no dependencies on each other, so spawn all three **in a single message** to run in parallel.

Record `S345_START` = current time.

**In one message**, issue all three Agent() calls simultaneously:

**Task A — Subagent 3: Migration Analysis**

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/3-migration-analysis.md`
2. Substitute all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4
3. Call: `Agent(subagent_type: "general-purpose", model: "sonnet", description: "Generate Oracle migration docs", prompt: <substituted>)`

**Task B — Subagent 4: AQ Migration**

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/4-aq-migration.md`
2. Substitute all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4
3. Call: `Agent(subagent_type: "general-purpose", model: "sonnet", description: "Generate AQ setup SQL & consumer Java", prompt: <substituted>)`

**Task C — Subagent 5: Stored Procedure & Trigger Migration**

1. Read the prompt template at: `${PLUGIN_ROOT}/skills/common/subagents/oracle/5-sp-trigger-migration.md`
2. Substitute all `<OUTPUT_DIR>` with the actual absolute output directory path from Step 4
3. Call: `Agent(subagent_type: "general-purpose", model: "sonnet", description: "Generate SP & trigger migration code", prompt: <substituted>)`

**Wait for all three Tasks to complete**, then:
- From Subagent 3 result: extract `DURATION_SECONDS` → store as `S3_DURATION`; extract `total_tokens` from `<usage>` block → store as `S3_TOKENS`
- From Subagent 4 result: extract `DURATION_SECONDS` → store as `S4_DURATION`; extract `total_tokens` from `<usage>` block → store as `S4_TOKENS`
- From Subagent 5 result: extract `DURATION_SECONDS` → store as `S5_DURATION`; extract `total_tokens` from `<usage>` block → store as `S5_TOKENS`
- Record `S345_WALL = max(S3_DURATION, S4_DURATION, S5_DURATION)`

**Check results independently (failures are isolated — one does not block the others):**
- **Subagent 3 fails** → Display error. Note schema analysis outputs remain on disk. Continue checking 4 and 5.
- **Subagent 4 fails** → Display error. Note prior outputs remain on disk. Continue checking 5.
- **Subagent 5 fails** → Display error. Note prior outputs remain on disk.
- Any SUCCESS → Note the relevant counts (COMPLEXITY_SCORE, QUEUES_CREATED, FILES_GENERATED) for the summary.

---

### STEP 11: Display Final Summary with Metrics

Read `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/reference/final-summary.md` and display what it specifies: the combined results of all subagents, then the timing and token usage table. The file also says how the totals are computed. Display both for a partial run as well (see Error Handling).

---

## Error Handling

- If AskUserQuestion fails or user cancels → stop execution and inform the user
- If configuration write/update fails → show error and do not proceed to subagents
- If **Subagent 0 fails** (API connection test) → show error with resolution hints (check host/port/service, verify credentials, ensure Oracle listener is running, verify network connectivity), **STOP** (do not spawn Subagent 1, 2, 3, 4, or 5)
- If **Subagent 1 fails** (DB connection/extraction error) → show error with resolution hints, **STOP** (do not spawn Subagent 2, 3, 4, or 5)
- If **Subagent 2 fails** (report generation error) → show error, note that `raw_schema_data.json` is available on disk, **STOP** (do not spawn Subagent 3, 4, or 5 — Subagents 4 and 5 need the schema report for table/column context)
- If **Subagent 3 fails** (migration analysis error) → show error, note that schema report is still on disk. Subagents 4 and 5 ran in parallel and are unaffected.
- If **Subagent 4 fails** (AQ migration error) → show error, note that all prior outputs are still on disk. Subagents 3 and 5 ran in parallel and are unaffected.
- If **Subagent 5 fails** (SP & trigger migration error) → show error, note that all prior outputs are still on disk. Subagents 3 and 4 ran in parallel and are unaffected.

Partial outputs are always preserved — if extraction succeeds but later steps fail, earlier output files remain on disk for manual inspection.

---

## Subagent Architecture

This command uses **6 subagents** — 3 sequential then 3 parallel — to isolate heavy processing from the main conversation:

```
SA0 (Bash) → SA1 (Bash) → SA2 (general-purpose) → ┌─ SA3 (general-purpose) ─┐
                                                     ├─ SA4 (general-purpose) ─┤ → Summary
                                                     └─ SA5 (general-purpose) ─┘
```

| Subagent | Type | Phase | Purpose | Returns |
|----------|------|-------|---------|---------|
| 0 | Bash | Sequential | Test DB connection through the extractor | SUCCESS/FAILURE + DB version |
| 1 | Bash | Sequential | Run `oracle_db_extractor.py` | SUCCESS/FAILURE + file path |
| 2 | general-purpose | Sequential | Generate `oracle_schema_report.md` from JSON + template | Executive summary |
| 3 | general-purpose | **Parallel** | Generate migration analysis + steps from report + reference docs | Complexity score + findings |
| 4 | general-purpose | **Parallel** | Generate AQ setup SQL + Java consumer code from triggers/SPs | Queues + files generated |
| 5 | general-purpose | **Parallel** | Generate Java code from PL/SQL + SP & trigger migration report | Files generated + complexity |

SA3, SA4, and SA5 are spawned simultaneously in a single message after SA2 completes. Expected speedup vs. sequential: ~33–55% reduction in wall-clock time for phases 3–5.

The SKILL.md files are **read directly by subagents** as instruction documents (the Skill tool is not invoked).

---

## Related Files

- **Subagent Prompts**: `${PLUGIN_ROOT}/skills/common/subagents/oracle/` (6 prompt templates: `0-test-connection.md` through `5-sp-trigger-migration.md`)
- **Analysis Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/analyze-oracle-schema/SKILL.md`
- **Report Template**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/analyze-oracle-schema/analyze-oracle-dbms_report.md`
- **Extractor Script**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/analyze-oracle-schema/scripts/oracle_db_extractor.py`
- **Migration Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-to-scalardb/SKILL.md`
- **Migration Templates**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-to-scalardb/templates/`
- **ScalarDB Reference**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-to-scalardb/reference/scalardb_reference.md`
- **AQ Migration Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-aq-to-scalardb/SKILL.md`
- **AQ Migration Reference**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-aq-to-scalardb/reference/aq-migration-strategy-guide.md`
- **AQ Migration Template**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-aq-to-scalardb/templates/scalardb_aq_migration_report.md`
- **AQ Official Docs**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-aq-to-scalardb/reference/AQ-official-docs/`
- **SP & Trigger Migration Skill**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-sp-trigger-to-scalardb/SKILL.md`
- **SP & Trigger Migration Reference**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-sp-trigger-to-scalardb/reference/migration-strategy-guide-sp-triggers-to-scalardb.md`
- **SP & Trigger Migration Template**: `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/migrate-oracle-sp-trigger-to-scalardb/templates/scalardb_sp_migration_report.md`
- **Configuration template** (Step 5, first run): `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/reference/databases-env-template.md`
- **Final summary format** (Step 11): `${PLUGIN_ROOT}/skills/architect/migration/migrate-oracle/reference/final-summary.md`
- **Config**: `.claude/configuration/databases.env`
