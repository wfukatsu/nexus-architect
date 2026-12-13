# Subagent Prompt: MySQL Connection Test

**Type:** Bash
**Description:** Tests MySQL connectivity by running the schema extractor's own connection test, so the test goes through the same guarded connection as the extraction: no production host without an explicit allowance, verified TLS off loopback, a read-only session. Returns the database product and version.

## Prompt

Test the MySQL database connection. Execute this exact command:

```bash
START_SECS=$(date +%s)

python "<PLUGIN_ROOT>/skills/architect/migration/migrate-mysql/analyze-mysql-schema/scripts/mysql_db_extractor.py" --test --config .claude/configuration/databases.env

END_SECS=$(date +%s)
DURATION_SECONDS=$((END_SECS - START_SECS))
echo "DURATION_SECONDS: $DURATION_SECONDS"
```

The password is not part of the command: the extractor reads it from the environment variable that `MYSQL_PASSWORD_ENV` names in the configuration file.

Parse the output line starting with `SUCCESS|` or `FAILURE|`:

- `SUCCESS|MySQL|<version>` — the connection works.
- `FAILURE|<message>` — the message says why. `Refusing to connect: …` is a refusal made before any connection: the host is recognised as production, or it is remote and `MYSQL_SSL_CA` is not set. Report it as it is; do not retry with another client or another command.

Report back in exactly this format:
- STATUS: SUCCESS or FAILURE
- If SUCCESS: include `databaseProduct` (MySQL) and `databaseVersion` from the response
- If FAILURE: include the error message
- DURATION_SECONDS: <elapsed seconds from START_SECS to END_SECS>
- SUMMARY: 1-line summary (e.g. "Connection verified: MySQL 8.0.32")

## Runtime Variables

| Variable | Source | Description |
|----------|--------|-------------|
| `<PLUGIN_ROOT>` | Plugin installation directory | Absolute path to the plugin root |
