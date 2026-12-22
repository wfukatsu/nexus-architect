"""Validation for the SQL migration manifest `/architect:design-sql-migration` emits.

`reports/03_design/sql-migration/sql-migration-manifest.json` is the canonical record of how each
inventoried statement moves to ScalarDB — the Markdown views are its projection — so the rules of
@rules/migration/sql-migration.md are checked here rather than trusted to prose. Every rule below guards a
mistake that reads fine: a statement nobody decided, an ERROR statement routed to ScalarDB SQL,
ScalarDB SQL chosen for an edition without it, dynamic SQL routed on the converter's word for one
rendering, application-side work that drops the semantics the converter flagged, a statement kept
on ScalarDB Native JDBC in a shape the driver refuses (`0AN01`) or without the shared connection
facts the route needs, a key naming a column the schema does not have, evidence that no longer
exists, a statement called verified with nothing to show for it, or a proof by a method its route cannot
take or against a module that is no longer generated.

Usage:  python3 tools/lib/sql_migration_manifest.py <project_dir>   (exit 1 on violations)
"""

import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from manifest_common import duplicates, load_manifest, report  # noqa: E402,F401

BASE = os.path.join("reports", "03_design", "sql-migration")
MANIFEST_PATH = os.path.join(BASE, "sql-migration-manifest.json")
INVENTORY_PATH = os.path.join(BASE, "sql-inventory.json")
SCHEMA_PATH = os.path.join(BASE, "schema.json")
TRACEABILITY_PATH = os.path.join("work", "traceability.json")
LABEL = "sql migration manifest"

ROUTES = ("schema", "scalardb_sql", "core_api", "plan", "app_side", "redesign", "retire", "native_jdbc",
          "postgres_sql")
STATUSES = ("OK", "WARN", "PLANNED", "ERROR")
# `native_jdbc` keeps the statement as the source database's own SQL through ScalarDB Native JDBC; the
# converter's verdict is recorded but does not constrain it, so every status may take it.
# `postgres_sql` runs the statement as PostgreSQL SQL through the ScalarDB PostgreSQL wire protocol (ScalarDB
# Cluster 3.20+ nodes, or the standalone scalardb-postgres-frontend): the frontend parses and plans it, so the
# converter is not in the path there either.
CONVERTED = {"schema", "scalardb_sql", "core_api", "app_side", "redesign", "retire", "native_jdbc", "postgres_sql"}
ALLOWED_ROUTES = {"OK": CONVERTED, "WARN": CONVERTED,
                  "PLANNED": {"plan", "app_side", "redesign", "retire", "native_jdbc", "postgres_sql"},
                  "ERROR": {"app_side", "redesign", "retire", "native_jdbc", "postgres_sql"}}
AUTOMATIC_ROUTES = {"schema", "scalardb_sql", "core_api", "plan", "native_jdbc", "postgres_sql"}
QUERY_ROUTES = {"scalardb_sql", "core_api", "plan", "native_jdbc", "postgres_sql"}
# The native driver wraps the vendor driver, so an ORM's generated SQL runs through it: JPQL may stay native.
# An ORM on its PostgreSQL dialect reaches the frontend through the PostgreSQL driver the same way.
JPQL_ROUTES = {"app_side", "redesign", "retire", "native_jdbc", "postgres_sql"}
EDITIONS = ("community", "enterprise_standard", "enterprise_premium")
SQL_EDITION = "enterprise_premium"
STORAGES = ("jdbc", "cassandra")
NATIVE_JDBC_STORAGE = "jdbc"
NATIVE_JDBC_ENGINES = ("postgresql", "mysql", "mariadb", "sqlserver", "oracle")
NATIVE_JDBC_ISOLATION = ("READ_COMMITTED", "SNAPSHOT", "SERIALIZABLE")
# Statement shapes ScalarDB Native JDBC refuses on a ScalarDB-managed table (SQLState 0AN01), matched on
# the inventory's masked text. Conservative on purpose: a shape the regex cannot see is the design's to
# confirm (an UPDATE of a key column, which only `keys[]` can tell).
_W = r"(?is)"
NATIVE_JDBC_REFUSED = (
    ("INSERT ... SELECT", re.compile(_W + r"\bINSERT\s+(?:IGNORE\s+)?INTO\b(?:(?!\bVALUES\b).)*?\bSELECT\b")),
    ("INSERT IGNORE", re.compile(_W + r"\bINSERT\s+IGNORE\b")),
    ("MERGE", re.compile(_W + r"^\s*MERGE\b")),
    ("ON CONFLICT", re.compile(_W + r"\bON\s+CONFLICT\b")),
    ("ON DUPLICATE KEY UPDATE", re.compile(_W + r"\bON\s+DUPLICATE\s+KEY\b")),
    ("UPDATE reading another table (FROM / JOIN / subquery)",
     re.compile(_W + r"^\s*UPDATE\b(?:.*?\b(?:FROM|JOIN)\b|.*?\(\s*SELECT\b)")),
    ("DELETE reading another table (USING / JOIN / subquery)",
     re.compile(_W + r"^\s*DELETE\b(?:.*?\b(?:USING|JOIN)\b|.*?\(\s*SELECT\b)")),
    ("RETURNING on UPDATE / DELETE", re.compile(_W + r"^\s*(?:UPDATE|DELETE)\b.*?\bRETURNING\b")),
    ("SELECT ... INTO", re.compile(_W + r"^\s*SELECT\b(?:(?!\bFROM\b).)*?\bINTO\b")),
    ("CREATE TABLE AS SELECT", re.compile(_W + r"\bCREATE\s+(?:\w+\s+)*TABLE\b.*?\bAS\s+SELECT\b")),
    ("CALL / EXEC", re.compile(_W + r"^\s*(?:CALL|EXEC|EXECUTE)\b|^\s*\{\s*call\b")),
    ("TRUNCATE", re.compile(_W + r"^\s*TRUNCATE\b")),
)
POSTGRES_DEPLOYMENTS = ("cluster", "standalone")
POSTGRES_REWRITES = ("as_written", "transpiled")
# `source.dialect` is the inventory's (sqlglot's) name, `postgres`; `postgresql` is accepted as its synonym.
POSTGRES_SOURCE_DIALECTS = ("postgres", "postgresql")
# Statement shapes the ScalarDB PostgreSQL frontend refuses with an error (the 3.20 SQL reference and
# limitations pages of the bundle's scalardb-postgres-frontend product), matched on the inventory's masked
# text. Conservative: what a regex cannot see — a function outside the ~165 the frontend implements, a
# RANGE / GROUPS frame with an offset, ON CONFLICT DO UPDATE on a key column — is left to verification.
# MERGE is not here: the frontend runs it since 3.20.2 (its limitations page); 3.20.0 and 3.20.1 refuse it,
# which the generated checklist says and verification finds.
POSTGRES_SQL_REFUSED = (
    ("COPY", re.compile(_W + r"^\s*COPY\b")),
    ("a cursor (DECLARE / FETCH / WHERE CURRENT OF)",
     re.compile(_W + r"^\s*(?:DECLARE\b.*?\bCURSOR\b|FETCH\b|MOVE\b|CLOSE\b)|\bWHERE\s+CURRENT\s+OF\b")),
    ("SELECT ... INTO", re.compile(_W + r"^\s*SELECT\b(?:(?!\bFROM\b).)*?\bINTO\b")),
    ("TABLESAMPLE", re.compile(_W + r"\bTABLESAMPLE\b")),
    ("CALL / EXECUTE of a procedure or function", re.compile(_W + r"^\s*(?:CALL|EXEC|EXECUTE|DO)\b|^\s*\{\s*call\b")),
    ("LISTEN / NOTIFY", re.compile(_W + r"^\s*(?:LISTEN|UNLISTEN|NOTIFY)\b")),
    ("a sequence (nextval / currval / setval)", re.compile(_W + r"\b(?:nextval|currval|setval|lastval)\s*\(")),
    ("an ordered-set aggregate (WITHIN GROUP)", re.compile(_W + r"\bWITHIN\s+GROUP\b")),
    ("a regular-expression function that returns what matched",
     re.compile(_W + r"\bregexp_(?:replace|match|matches|split_to_array|split_to_table|substr|instr|count)\s*\(")),
    ("to_number", re.compile(_W + r"\bto_number\s*\(")),
    ("LOCK TABLE", re.compile(_W + r"^\s*LOCK\b")),
)
APP_PATTERNS = ("read", "rmw", "conditional_write", "id_generation", "app_clock")
KEY_SOURCES = ("design-scalardb", "investigation", "source_ddl", "user")
VERIFICATION_STATUSES = ("pending", "verified", "failed", "skipped")
VERIFICATION_METHODS = ("golden", "difftest", "unit")
# Which route each method can prove (@rules/migration/sql-migration.md §7). `golden` runs the generated application-side
# query class; `difftest` compares a plan or ScalarDB SQL against the source, and a user's own differential run
# covers native_jdbc; `unit` is the application's own test and the only method for a native_jdbc statement besides
# difftest — it names the JUnit XML that shows the test ran (`test_results`). A method no tool or skill step
# produces is not listed: `plan_validate` was one, and a `plan` statement is proven by difftest or unit. Statements that are not migrated cannot be verified at all.
METHOD_ROUTES = {
    "golden": {"app_side"},
    "difftest": {"plan", "scalardb_sql", "native_jdbc", "postgres_sql"},
    "unit": {"schema", "scalardb_sql", "core_api", "plan", "app_side", "native_jdbc", "postgres_sql"},
}
NOT_MIGRATED = {"retire", "redesign"}
# The generator writes this file into each generated module; its `module_sha256` is the fingerprint a verified
# state is bound to (generate_migration.py `generate`, verify/common.py `module_fingerprint`).
MODULE_SUMMARY = "migration-summary.json"
GENERATED_BASE = os.path.join("generated", "sql-migration")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _list(value):
    return value if isinstance(value, list) else []


def _schema_tables(schema):
    """{table name: set of columns} from Schema Loader JSON keyed by `namespace.table`."""
    tables = {}
    for qualified, spec in (schema or {}).items():
        if isinstance(qualified, str) and isinstance(spec, dict):
            columns = spec.get("columns")
            tables[qualified.rpartition(".")[2]] = set(columns) if isinstance(columns, dict) else set()
    return tables


def _validate_target(manifest, errors):
    target = manifest.get("target")
    if not isinstance(target, dict):
        errors.append("target: must be an object")
        return None, None
    edition = target.get("edition")
    if edition not in EDITIONS:
        errors.append("target.edition must be one of %s" % "/".join(EDITIONS))
        edition = None
    if target.get("storage") not in STORAGES:
        errors.append("target.storage must be one of %s" % "/".join(STORAGES))
    return edition, target


def _validate_native_jdbc_target(target, errors):
    """The connection facts every `native_jdbc` statement shares; checked once, when the route is used."""
    native = target.get("native_jdbc")
    if not isinstance(native, dict):
        errors.append("target.native_jdbc is required when a statement takes route native_jdbc "
                      "(engine, isolation_level, database)")
        return
    if target.get("storage") != NATIVE_JDBC_STORAGE:
        errors.append("route native_jdbc needs target.storage %s — the driver runs on the one relational "
                      "database ScalarDB manages" % NATIVE_JDBC_STORAGE)
    engine = native.get("engine")
    if engine not in NATIVE_JDBC_ENGINES:
        errors.append("target.native_jdbc.engine must be one of %s" % "/".join(NATIVE_JDBC_ENGINES))
    isolation = native.get("isolation_level")
    if isolation not in NATIVE_JDBC_ISOLATION:
        errors.append("target.native_jdbc.isolation_level must be one of %s — the level every ScalarDB "
                      "application on the shared tables also uses" % "/".join(NATIVE_JDBC_ISOLATION))
    elif engine == "oracle" and isolation == "SERIALIZABLE":
        errors.append("target.native_jdbc: SERIALIZABLE is refused on oracle (0AN01); use SNAPSHOT or READ_COMMITTED")
    if not _text(native.get("database")):
        errors.append("target.native_jdbc.database is required — the single database the connection targets")


def _refused_native_shape(sql):
    for label, pattern in NATIVE_JDBC_REFUSED:
        if pattern.search(sql):
            return label
    return None


def _validate_route_payload(sid, entry, route, codes, errors):
    if route == "app_side":
        app = entry.get("app_side") if isinstance(entry.get("app_side"), dict) else {}
        if app.get("pattern") not in APP_PATTERNS:
            errors.append("%s: app_side.pattern must be one of %s" % (sid, "/".join(APP_PATTERNS)))
        if "APP_SEMANTICS" in codes:
            semantics = app.get("semantics")
            if not isinstance(semantics, list) or not semantics:
                errors.append("%s: APP_SEMANTICS findings need app_side.semantics — what the code keeps, and how" % sid)
            else:
                for j, item in enumerate(semantics):
                    if not isinstance(item, dict) or not _text(item.get("note")) or not _text(item.get("handling")):
                        errors.append("%s: app_side.semantics[%d] needs note and handling" % (sid, j))
    elif route == "redesign":
        redesign = entry.get("redesign")
        if not isinstance(redesign, dict) or not _text(redesign.get("proposal")):
            errors.append("%s: redesign.proposal is required" % sid)
    elif route == "retire":
        retire = entry.get("retire")
        if not isinstance(retire, dict) or not _text(retire.get("evidence")):
            errors.append("%s: retire.evidence is required — why the statement is not migrated" % sid)
    elif route == "plan":
        plan = entry.get("plan")
        limit = plan.get("row_limit") if isinstance(plan, dict) else None
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            errors.append("%s: plan.row_limit must be a positive integer" % sid)


def _refused_postgres_shape(sql):
    for label, pattern in POSTGRES_SQL_REFUSED:
        if pattern.search(sql):
            return label
    return None


def _validate_postgres_target(target, errors):
    """The connection facts every `postgres_sql` statement shares; checked once, when the route is used."""
    postgres = target.get("postgres")
    if not isinstance(postgres, dict):
        errors.append("target.postgres is required when a statement takes route postgres_sql "
                      "(deployment, database)")
        return
    deployment = postgres.get("deployment")
    if deployment not in POSTGRES_DEPLOYMENTS:
        errors.append("target.postgres.deployment must be one of %s — the frontend inside ScalarDB Cluster "
                      "nodes, or the standalone server" % "/".join(POSTGRES_DEPLOYMENTS))
    elif deployment == "cluster" and target.get("edition") == "community":
        errors.append("target.postgres.deployment cluster needs ScalarDB Cluster (an Enterprise edition); "
                      "under community the frontend runs standalone, without authentication or TLS")
    if not _text(postgres.get("database")):
        errors.append("target.postgres.database is required — the ScalarDB namespace clients connect to as "
                      "their database")


def _validate_postgres_statement(sid, entry, stmt, source_dialect, errors):
    sql = stmt.get("sql") if isinstance(stmt.get("sql"), str) else ""
    shape = _refused_postgres_shape(sql)
    if shape:
        errors.append("%s: statement shape the PostgreSQL frontend refuses: %s; take app_side or redesign"
                      % (sid, shape))
    payload = entry.get("postgres_sql") if isinstance(entry.get("postgres_sql"), dict) else {}
    rewrite = payload.get("rewrite")
    if rewrite is not None and rewrite not in POSTGRES_REWRITES:
        errors.append("%s: postgres_sql.rewrite must be one of %s" % (sid, "/".join(POSTGRES_REWRITES)))
    elif stmt.get("language") == "jpql":
        pass  # the ORM writes the SQL on its PostgreSQL dialect: there is no statement text to rewrite
    elif source_dialect and source_dialect not in POSTGRES_SOURCE_DIALECTS and rewrite != "transpiled":
        errors.append("%s: a %s statement takes route postgres_sql only with postgres_sql.rewrite transpiled "
                      "— it is rewritten to PostgreSQL SQL, and only verification proves the rewrite"
                      % (sid, source_dialect))
    elif source_dialect in POSTGRES_SOURCE_DIALECTS and rewrite == "transpiled":
        errors.append("%s: postgres_sql.rewrite transpiled on a PostgreSQL source — the statement runs as "
                      "written" % sid)


def _validate_native_jdbc_statement(sid, stmt, errors):
    sql = stmt.get("sql") if isinstance(stmt.get("sql"), str) else ""
    shape = _refused_native_shape(sql)
    if shape:
        errors.append("%s: statement shape the native driver refuses (0AN01): %s; take app_side or redesign"
                      % (sid, shape))


def _validate_verification(sid, entry, errors, proofs=True):
    """`proofs=False` skips what a proof must show (method, route, evidence, fingerprint). The generator and the
    verification harnesses read manifests with it: a proof they cannot back is what they replace, not a reason to
    refuse to run. The CLI validator always checks proofs."""
    verification = entry.get("verification")
    if not isinstance(verification, dict):
        errors.append("%s: verification must be an object" % sid)
        return
    status = verification.get("status")
    if status not in VERIFICATION_STATUSES:
        errors.append("%s: verification.status must be one of %s" % (sid, "/".join(VERIFICATION_STATUSES)))
        return
    if status in ("verified", "failed") and proofs:
        method, route = verification.get("method"), entry.get("route")
        if method not in VERIFICATION_METHODS:
            errors.append("%s: verification.method must be one of %s" % (sid, "/".join(VERIFICATION_METHODS)))
        elif route not in METHOD_ROUTES[method]:
            errors.append("%s: method %s cannot verify route %s; allowed: %s (@rules/migration/sql-migration.md §7)"
                          % (sid, method, route, "/".join(sorted(METHOD_ROUTES[method]))))
        if status == "verified" and route in NOT_MIGRATED:
            errors.append("%s: a statement on route %s is not migrated and cannot be verified" % (sid, route))
        if not _text(verification.get("evidence")):
            errors.append("%s: verification.evidence is required when status is %s" % (sid, status))
        if not (isinstance(verification.get("module_sha256"), str) and FINGERPRINT.fullmatch(verification["module_sha256"])):
            errors.append("%s: verification.module_sha256 is required when status is %s — the fingerprint of the "
                          "generated module the proof ran against" % (sid, status))
        if method == "unit":
            results = verification.get("test_results")
            if not (isinstance(results, list) and results and all(_text(r) for r in results)):
                errors.append("%s: verification.test_results is required when method is unit — the JUnit XML "
                              "file(s) of the application's test run, as paths inside the project" % sid)
    if status == "skipped" and not _text(verification.get("reason")):
        errors.append("%s: verification.reason is required when status is skipped" % sid)


def _module_fingerprints(project_dir):
    """The fingerprints of the generated modules under generated/sql-migration/, or None when there are none yet."""
    found = set()
    for summary in glob.glob(os.path.join(project_dir, GENERATED_BASE, "*", MODULE_SUMMARY)):
        try:
            with open(summary, encoding="utf-8") as handle:
                value = json.load(handle).get("module_sha256")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(value, str) and FINGERPRINT.fullmatch(value):
            found.add(value)
    return found or None


def _junit_counts(path):
    """(tests, failed) over the <testsuite> elements of a JUnit XML file; None when it is not one."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if not suites:
        return None
    tests = failed = 0
    for suite in suites:
        try:
            tests += int(suite.get("tests", 0))
            failed += int(suite.get("failures", 0)) + int(suite.get("errors", 0))
        except ValueError:
            return None
    return tests, failed


def _validate_unit_results(project_dir, sid, verification, errors):
    """A unit proof is the application's own test run: its JUnit XML must be in the project, must have run at
    least one test, and must agree with the state — no failure for `verified`, at least one for `failed`."""
    results = verification.get("test_results")
    if not (isinstance(results, list) and results and all(_text(r) for r in results)):
        return  # reported by _validate_verification
    tests = failed = 0
    for rel in results:
        if os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
            errors.append("%s: verification.test_results %s must be a path inside the project" % (sid, rel))
            return
        counts = _junit_counts(os.path.join(project_dir, rel))
        if counts is None:
            errors.append("%s: verification.test_results %s is not a JUnit XML file in the project" % (sid, rel))
            return
        tests, failed = tests + counts[0], failed + counts[1]
    if tests == 0:
        errors.append("%s: verification.test_results ran no test — a unit proof needs at least one" % sid)
    elif verification["status"] == "verified" and failed:
        errors.append("%s: verification.test_results records %d failed test(s); the state cannot be verified"
                      % (sid, failed))
    elif verification["status"] == "failed" and not failed:
        errors.append("%s: verification.test_results records no failed test; the state cannot be failed" % sid)


def _validate_verified_evidence(project_dir, statements, modules, errors):
    """A verified or failed state must point at evidence that exists, names the statement and carries the
    fingerprint of a generated module. A harness's JSON evidence must record that very outcome."""
    for entry in statements:
        verification = entry.get("verification") if isinstance(entry, dict) else None
        if not isinstance(verification, dict) or verification.get("status") not in ("verified", "failed"):
            continue
        sid = entry.get("id")
        evidence, fingerprint = verification.get("evidence"), verification.get("module_sha256")
        if not _text(evidence):
            continue  # reported by _validate_verification
        if os.path.isabs(evidence) or ".." in evidence.replace("\\", "/").split("/"):
            errors.append("%s: verification.evidence must be a path inside the project" % sid)
            continue
        path = os.path.join(project_dir, evidence)
        if not os.path.isfile(path):
            errors.append("%s: verification.evidence %s does not exist" % (sid, evidence))
            continue
        if modules is not None and fingerprint not in modules:
            errors.append("%s: verification.module_sha256 is not the fingerprint of any generated module: the module "
                          "was regenerated since the proof ran, or the state was copied from elsewhere. Run "
                          "verify-sql-migration again, or set the state to pending" % sid)
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        if not re.search(r"(?<![A-Za-z0-9-])%s(?![0-9])" % re.escape(sid), text):
            errors.append("%s: verification.evidence %s does not name %s" % (sid, evidence, sid))
        if not isinstance(fingerprint, str) or fingerprint not in text:
            errors.append("%s: verification.evidence %s does not carry the module fingerprint" % (sid, evidence))
        if verification.get("method") == "unit":
            _validate_unit_results(project_dir, sid, verification, errors)
        try:
            document = json.loads(text)
        except ValueError:
            continue
        if not isinstance(document, dict) or not isinstance(document.get("results"), list):
            continue
        wanted = "pass" if verification["status"] == "verified" else "fail"
        if not any(isinstance(r, dict) and r.get("id") == sid and r.get("method") == verification.get("method")
                   and r.get("outcome") == wanted for r in document["results"]):
            errors.append("%s: verification.evidence %s records no %s %s outcome for %s"
                          % (sid, evidence, verification.get("method"), wanted, sid))
        if "module_sha256" in document and document["module_sha256"] != fingerprint:
            errors.append("%s: verification.evidence %s was produced against another module" % (sid, evidence))


def _validate_keys(manifest, schema, errors):
    keys = manifest.get("keys", [])
    if not isinstance(keys, list):
        errors.append("keys: must be an array")
        return
    tables = _schema_tables(schema) if isinstance(schema, dict) else None
    for i, key in enumerate(keys):
        where = "keys[%d]" % i
        if not isinstance(key, dict):
            errors.append("%s: entry must be an object" % where)
            continue
        table = key.get("table")
        partition = key.get("partition_key")
        if not isinstance(partition, list) or not partition:
            errors.append("%s: partition_key must be a non-empty array" % where)
        if key.get("source") not in KEY_SOURCES:
            errors.append("%s: source must be one of %s" % (where, "/".join(KEY_SOURCES)))
        if not _text(key.get("rationale")):
            errors.append("%s: rationale is required" % where)
        if tables is None:
            continue
        if table not in tables:
            errors.append("%s: table %s is not in the schema" % (where, table))
            continue
        for column in _list(partition) + _list(key.get("clustering_key")) + _list(key.get("secondary_indexes")):
            if column not in tables[table]:
                errors.append("%s: %s is not a column of %s" % (where, column, table))


def _validate_evidence(project_dir, statements, errors):
    for stmt in statements:
        origin = stmt.get("origin") if isinstance(stmt, dict) else None
        if not isinstance(origin, dict) or not _text(origin.get("path")):
            continue
        sid = stmt.get("id")
        path = os.path.join(project_dir, origin["path"])
        if not os.path.isfile(path):
            errors.append("%s: source file %s does not exist" % (sid, origin["path"]))
            continue
        lines = origin.get("lines")
        if not (isinstance(lines, list) and len(lines) == 2 and all(isinstance(n, int) for n in lines)):
            errors.append("%s: origin.lines must be [first, last]" % sid)
            continue
        with open(path, "rb") as handle:
            count = handle.read().count(b"\n") + 1
        if lines[1] > count or lines[0] < 1:
            errors.append("%s: origin lines %d-%d are past the end of %s" % (sid, lines[0], lines[1], origin["path"]))


def validate_sql_migration_manifest(manifest, project_dir=None, inventory=None, schema=None, traceability=None,
                                    modules=None, proofs=True):
    """Violations of @rules/migration/sql-migration.md. `inventory` / `schema` / `traceability` are the parsed
    side files; a check that needs one is skipped when it is None. `modules` is the set of generated-module
    fingerprints a verified state may be bound to (None: no module is generated yet, so none can be checked)."""
    if not isinstance(manifest, dict):
        return ["%s: must be an object" % LABEL]
    errors = []
    edition, target = _validate_target(manifest, errors)
    native_used = False
    postgres_used = False
    source = manifest.get("source") if isinstance(manifest.get("source"), dict) else {}
    source_dialect = source.get("dialect") if isinstance(source.get("dialect"), str) else None
    inventory_statements = [s for s in _list((inventory or {}).get("statements")) if isinstance(s, dict)] \
        if isinstance(inventory, dict) else None
    by_id = {s.get("id"): s for s in inventory_statements or []}
    nodes = {n.get("id") for n in _list(traceability.get("nodes")) if isinstance(n, dict)} \
        if isinstance(traceability, dict) else None

    statements = manifest.get("statements")
    if not isinstance(statements, list):
        errors.append("statements: must be an array")
        statements = []
    decided = {}
    for i, entry in enumerate(statements):
        if not isinstance(entry, dict):
            errors.append("statements[%d]: entry must be an object" % i)
            continue
        sid = entry.get("id") if _text(entry.get("id")) else "statements[%d]" % i
        decided[sid] = decided.get(sid, 0) + 1
        if decided[sid] == 2:
            errors.append("%s: decided more than once" % sid)
        if decided[sid] > 1:
            continue
        if inventory_statements is not None and sid not in by_id:
            errors.append("%s: decision for a statement not in the inventory" % sid)
        stmt = by_id.get(sid, {})

        converter = entry.get("converter")
        status, codes = None, []
        if not isinstance(converter, dict):
            errors.append("%s: converter must be an object" % sid)
        else:
            status = converter.get("status")
            codes = _list(converter.get("codes"))
            if status not in STATUSES:
                errors.append("%s: converter.status must be one of %s" % (sid, "/".join(STATUSES)))
                status = None
        if not _text(entry.get("rationale")):
            errors.append("%s: rationale is required" % sid)

        route = entry.get("route")
        if route not in ROUTES:
            errors.append("%s: route must be one of %s" % (sid, "/".join(ROUTES)))
        else:
            if status and route not in ALLOWED_ROUTES[status]:
                errors.append("%s: converter status %s cannot take route %s" % (sid, status, route))
            if route == "schema" and stmt and stmt.get("category") != "ddl":
                errors.append("%s: route schema is only for DDL" % sid)
            if stmt.get("category") == "ddl" and route in QUERY_ROUTES:
                errors.append("%s: DDL cannot take route %s" % (sid, route))
            if stmt.get("language") == "jpql" and route not in JPQL_ROUTES:
                errors.append("%s: JPQL cannot take route %s" % (sid, route))
            if route == "scalardb_sql" and edition and edition != SQL_EDITION:
                errors.append("%s: route scalardb_sql needs ScalarDB SQL (%s); use core_api or app_side under %s"
                              % (sid, SQL_EDITION, edition))
            if stmt.get("dynamic") and route in AUTOMATIC_ROUTES:
                confirmation = entry.get("confirmation")
                if not (isinstance(confirmation, dict) and confirmation.get("by") == "user"
                        and _text(confirmation.get("note"))):
                    errors.append("%s: dynamic statement on route %s needs confirmation by the user "
                                  "(which variants were expanded and converted)" % (sid, route))
            if route == "native_jdbc":
                native_used = True
                _validate_native_jdbc_statement(sid, stmt, errors)
            if route == "postgres_sql":
                postgres_used = True
                _validate_postgres_statement(sid, entry, stmt, source_dialect, errors)
            _validate_route_payload(sid, entry, route, codes, errors)

        upstream = entry.get("upstream", [])
        if not isinstance(upstream, list):
            errors.append("%s: upstream must be an array" % sid)
        elif nodes is not None:
            for node in upstream:
                if node not in nodes:
                    errors.append("%s: upstream %s is not a node in %s" % (sid, node, TRACEABILITY_PATH))
        _validate_verification(sid, entry, errors, proofs)

    if inventory_statements is not None:
        for stmt in inventory_statements:
            if stmt.get("id") not in decided:
                errors.append("%s: in the inventory but has no decision" % stmt.get("id"))
    if native_used and target is not None:
        _validate_native_jdbc_target(target, errors)
    if postgres_used and target is not None:
        _validate_postgres_target(target, errors)
    _validate_keys(manifest, schema, errors)
    if project_dir is not None and inventory_statements is not None:
        _validate_evidence(project_dir, inventory_statements, errors)
    if project_dir is not None and proofs:
        _validate_verified_evidence(project_dir, statements, modules, errors)
    return errors


def _read_json(project_dir, relative, label, errors, required=True):
    path = os.path.join(project_dir, relative)
    if not os.path.isfile(path):
        if required:
            errors.append("%s: %s does not exist" % (label, relative))
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        errors.append("%s: %s is unreadable — %s" % (label, relative, exc))
        return None


def _validate_project(manifest, project_dir, proofs=True):
    errors = []
    inputs = manifest.get("inputs") if isinstance(manifest, dict) and isinstance(manifest.get("inputs"), dict) else {}
    inventory = _read_json(project_dir, inputs.get("inventory") or INVENTORY_PATH, "inputs.inventory", errors)
    schema = _read_json(project_dir, inputs.get("schema") or SCHEMA_PATH, "inputs.schema", errors)
    traceability = _read_json(project_dir, TRACEABILITY_PATH, "traceability", errors, required=False)
    modules = _module_fingerprints(project_dir)
    return errors + validate_sql_migration_manifest(manifest, project_dir, inventory, schema, traceability, modules,
                                                    proofs)


def load_and_validate(project_dir, proofs=True):
    """(manifest, errors). `proofs=False` is for the generator and the verification harnesses, which must run on a
    manifest whose proofs they are about to replace; see _validate_verification."""
    return load_manifest(project_dir, MANIFEST_PATH, LABEL, lambda m, d: _validate_project(m, d, proofs))


def main(argv):
    project_dir = argv[1] if len(argv) > 1 else "."
    manifest, errors = load_and_validate(project_dir)
    return report(manifest, errors, project_dir, LABEL, "statements")


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
