# Subagent Prompt: Oracle Connection Test

**Type:** Bash
**Description:** Tests Oracle connectivity by running the schema extractor's own connection test, so the test goes through the same guarded connection as the extraction: no production host without an explicit allowance, TCPS off loopback, a read-only session. Returns the database product and version.

## Prompt

Test the Oracle database connection. Execute this exact command:

```bash
START_SECS=$(date +%s)

python "<PLUGIN_ROOT>/skills/architect/migration/migrate-oracle/analyze-oracle-schema/scripts/oracle_db_extractor.py" --test --config .claude/configuration/databases.env

END_SECS=$(date +%s)
DURATION_SECONDS=$((END_SECS - START_SECS))
echo "DURATION_SECONDS: $DURATION_SECONDS"
```

The password is not part of the command: the extractor reads it from the environment variable that `ORACLE_PASSWORD_ENV` names in the configuration file.

Parse the output line starting with `SUCCESS|` or `FAILURE|`:

- `SUCCESS|Oracle|<version>` — the connection works.
- `FAILURE|<message>` — the message says why. `Refusing to connect: …` is a refusal made before any connection: the host is recognised as production, or it is remote and the server does not accept TCPS. Report it as it is; do not retry with another client or another command.

Then write the result to `<OUTPUT_DIR>/connection_test_response.json`: `{"success": true, "databaseVersion": "<version>"}` on success, `{"success": false, "message": "<message>"}` on failure.

Report back in exactly this format:
- STATUS: SUCCESS or FAILURE
- If SUCCESS: include `databaseProduct` (Oracle) and `databaseVersion` from the response
- If FAILURE: include the error message
- DURATION_SECONDS: <elapsed seconds from START_SECS to END_SECS>
- SUMMARY: 1-line summary (e.g. "Connection verified: Oracle Database 19c Enterprise Edition")

## Runtime Variables

| Variable | Source | Description |
|----------|--------|-------------|
| `<PLUGIN_ROOT>` | Plugin installation directory | Absolute path to the plugin root |
| `<OUTPUT_DIR>` | `OUTPUT_DIR` from config | Absolute path to output directory |
