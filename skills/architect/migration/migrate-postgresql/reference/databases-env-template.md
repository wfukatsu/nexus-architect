# `databases.env` template (PostgreSQL migration)

Read by `/architect:migrate-postgresql` at Step 5, on a first run only — when
`.claude/configuration/databases.env` does not exist yet. Write the block below to that file with
every `<...>` placeholder replaced by the value collected in Steps 2-4. The sections of the other
databases are written with their defaults, so that a later migration of one of them finds its keys.

```properties
# =============================================================================
# CONSOLIDATED DATABASE CONFIGURATION
# =============================================================================
# Single configuration file for all database migration skills
# =============================================================================

# ACTIVE DATABASE SELECTION
ACTIVE_DATABASE=postgresql

# SHARED OUTPUT CONFIGURATION (ABSOLUTE PATH REQUIRED)
OUTPUT_DIR=<collected_output_dir>

# ScalarDB target version — resolve the current stable release before setting this
# (rules/delivery/dependency-versions.md: gh release list -R scalar-labs/scalardb, or
#  repo1.maven.org/maven2/com/scalar-labs/scalardb/maven-metadata.xml)
SCALARDB_TARGET_VERSION=<resolved-stable-version>

# =============================================================================
# POSTGRESQL CONFIGURATION
# =============================================================================
POSTGRES_HOST=<collected_host>
POSTGRES_PORT=<collected_port>
POSTGRES_DATABASE=<collected_database>
POSTGRES_USER=<collected_user>
POSTGRES_PASSWORD_ENV=<collected_password_env>
POSTGRES_SSL_ROOT_CERT=<path to the CA certificate; required unless the host is local>
# POSTGRES_ALLOW_PRODUCTION=true   # only after the database owner agreed; a production host is refused without it
POSTGRES_SCHEMA=<collected_schema>
POSTGRES_REPORT_FILENAME=postgresql_schema_report.md
POSTGRES_SCALARDB_NAMESPACE=<lowercase of collected_database or collected_schema>
POSTGRES_INCLUDE_PLPGSQL_SOURCE=<collected_plpgsql_source>
POSTGRES_CONNECTION_TIMEOUT=30
POSTGRES_QUERY_TIMEOUT=300

# =============================================================================
# MYSQL CONFIGURATION (defaults - not yet configured)
# =============================================================================
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=your_database
MYSQL_USER=your_username
MYSQL_PASSWORD_ENV=MYSQL_PASSWORD
MYSQL_REPORT_FILENAME=mysql_schema_report.md
MYSQL_SCALARDB_NAMESPACE=
MYSQL_INCLUDE_SOURCE=false
MYSQL_CHARSET=utf8mb4
MYSQL_CONNECTION_TIMEOUT=30

# =============================================================================
# ORACLE CONFIGURATION (defaults - not yet configured)
# =============================================================================
ORACLE_HOST=localhost
ORACLE_PORT=1521
ORACLE_SERVICE=ORCL
ORACLE_USER=your_username
ORACLE_PASSWORD_ENV=ORACLE_PASSWORD
ORACLE_SCHEMA=
ORACLE_REPORT_FILENAME=oracle_schema_report.md
ORACLE_SCALARDB_NAMESPACE=
ORACLE_INCLUDE_PLSQL_SOURCE=false
# ORACLE_WALLET_LOCATION=<directory of the wallet; only when the server's certificate is not in the system trust store>
# ORACLE_WALLET_PASSWORD_ENV=<name of the environment variable that holds the wallet password>

# =============================================================================
# END OF CONFIGURATION
# =============================================================================
```
