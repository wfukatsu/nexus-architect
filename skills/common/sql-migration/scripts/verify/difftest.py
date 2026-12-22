#!/usr/bin/env python3
"""Differential test of a generated SQL migration: the source database against ScalarDB, per statement.

    python3 difftest.py --project-dir DIR --profile private/profile.json --scalardb-properties scalardb.properties \
        --fetcher core|jdbc --out generated/sql-migration/<target> [--id SQM-###]... [--record]

For every read routed to `plan` or `scalardb_sql`, the full original statement runs on the source database and the
migrated route runs on ScalarDB (the generated plan through the runtime, or the generated ScalarDB SQL, which needs
--fetcher jdbc and a licensed ScalarDB Cluster); the result sets are compared. ScalarDB must hold the same rows as
the source for the tables involved. Writes and other routes are recorded as skipped with the reason.

Writes an evidence file under reports/09_verification/sql-migration/ and, with --record, the verification states
into the manifest. Exit 0: no failure; 1: at least one failure or a fatal error.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[4] / "tools" / "lib"))

import inventory as inventory_module  # noqa: E402
from verify import common  # noqa: E402

# A bind marker in the masked SQL: `?`, or `:name` that is not a PostgreSQL `::type` cast. Masked literals are
# removed first, since masking itself writes `'?'`.
BIND_MARKER = re.compile(r"\?|(?<![:\w]):[A-Za-z_]\w*")

SKIP_REASONS = {
    "core_api": "Core API implementations are verified by unit tests against a real engine",
    "app_side": "application-side code is verified by golden checks",
}


def _skip(sid, reason):
    return {"id": sid, "method": "difftest", "outcome": "skipped", "reason": reason}


NO_FRONTEND = ("no PostgreSQL frontend profile was given (--postgres-profile); the statement runs through the "
               "ScalarDB PostgreSQL wire protocol and can only be compared there")


def run(manifest, inventory, project_dir, source, runner, fetcher, generated_dir, ids=None, frontend=None):
    dialect = manifest["source"]["dialect"]
    statements = {s["id"]: s for s in inventory["statements"]}
    generated = Path(generated_dir)
    results = []
    for entry in manifest["statements"]:
        sid, route = entry["id"], entry["route"]
        if ids and sid not in ids:
            continue
        stmt = statements.get(sid)
        if stmt is None or route in ("schema", "redesign", "retire"):
            continue
        if route in SKIP_REASONS:
            results.append(_skip(sid, SKIP_REASONS[route]))
            continue
        if route == "native_jdbc":
            results.append(_skip(sid, "kept native: compare it with the application's own tests against the driver"))
            continue
        if route == "postgres_sql" and stmt.get("language") == "jpql":
            results.append(_skip(sid, "JPQL: the ORM writes the SQL; prove it with the application's tests"))
            continue
        if route == "postgres_sql" and frontend is None:
            results.append(_skip(sid, NO_FRONTEND))
            continue
        if stmt["category"] != "query":
            results.append(_skip(sid, "writes change state; verify them with unit tests, not result sets"))
            continue
        if route == "scalardb_sql" and fetcher != "jdbc":
            results.append(_skip(sid, "ScalarDB SQL needs ScalarDB Cluster and a license (--fetcher jdbc)"))
            continue
        if stmt.get("binds") or BIND_MARKER.search(stmt["sql"].replace("'?'", "")):
            results.append(_skip(sid, "the statement takes bind parameters; prove it with golden or unit tests"))
            continue
        try:
            text = inventory_module.statement_text(stmt, project_dir=project_dir)
        except inventory_module.StaleEvidence:
            results.append(_skip(sid, "source changed since the inventory"))
            continue
        try:
            _, expected = source.rows(text)
            if route == "postgres_sql":
                # The PostgreSQL text the module ships — the source's own, or its transpiled rewrite — run
                # the way the application runs it: through the frontend.
                shipped = (generated / "src/main/resources/postgres" / f"{sid}.sql").read_text(encoding="utf-8")
                _, actual = frontend.rows(shipped.strip().rstrip(";").strip())
            elif route == "plan":
                actual = runner.plan(generated / "src/main/resources/plans" / f"{sid}.plan.json", fetcher)
            else:
                converted = (generated / "src/main/resources/sql" / f"{sid}.sql").read_text(encoding="utf-8")
                actual = runner.sql(converted.strip().rstrip(";").strip())
        except Exception as exc:  # noqa: BLE001 — a harness failure is reported, never a verdict
            results.append({"id": sid, "method": "difftest", "outcome": "error", "reason": type(exc).__name__})
            continue
        same, detail = common.same_rows(expected, actual, common.is_ordered(text, dialect))
        if same and not expected:
            # Two empty result sets are equal and prove nothing: ScalarDB not loaded yet, or a
            # filter that matches no row on either side. A skip keeps an earlier proof and never
            # creates one.
            results.append(_skip(sid, "0 rows on both sides: nothing was compared — load the source rows "
                                      "into ScalarDB, or prove the statement with a golden capture"))
            continue
        results.append({"id": sid, "method": "difftest", "outcome": "pass", "rows": len(expected)} if same else
                       {"id": sid, "method": "difftest", "outcome": "fail", "reason": detail})
    return results


def main(argv=None):
    from sql_migration_manifest import INVENTORY_PATH, MANIFEST_PATH, load_and_validate

    ap = argparse.ArgumentParser(description="Differential test of a generated SQL migration.")
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--profile", required=True, help="source database profile (environment references)")
    ap.add_argument("--scalardb-properties", required=True)
    ap.add_argument("--postgres-profile", help="profile of the ScalarDB PostgreSQL frontend (environment references; "
                                               "product postgresql, database = the namespace) for route postgres_sql")
    ap.add_argument("--fetcher", default="core", choices=["core", "jdbc"])
    ap.add_argument("--out", required=True, help="the generated module")
    ap.add_argument("--id", action="append", help="verify only this statement (repeatable)")
    ap.add_argument("--record", action="store_true", help="write the verification states into the manifest")
    args = ap.parse_args(argv)
    project = Path(args.project_dir)
    try:
        manifest, errors = load_and_validate(str(project), proofs=False)  # the proofs this run records replace them
        if manifest is None or errors:
            raise ValueError("the manifest is missing or not valid; run design-sql-migration")
        inventory = json.loads((project / (manifest["inputs"].get("inventory") or INVENTORY_PATH)).read_text(encoding="utf-8"))
        module = common.module_fingerprint(args.out)  # the module these results are about; refuses an ungenerated one
        config = common.source_config(json.loads(Path(args.profile).read_text(encoding="utf-8")))
        frontend_cfg = (common.frontend_config(json.loads(Path(args.postgres_profile).read_text(encoding="utf-8")))
                        if args.postgres_profile else None)
        source = common.SourceDatabase(config)
        frontend = None
        try:
            frontend = common.FrontendDatabase(frontend_cfg) if frontend_cfg else None
            # The runner serves the plan and scalardb_sql routes; a manifest with neither needs no JVM.
            needs_runner = any(e["route"] in ("plan", "scalardb_sql") for e in manifest["statements"])
            runner = (common.ResidualRunner(args.scalardb_properties, binary=common.runner_path(project))
                      if needs_runner else None)
            results = run(manifest, inventory, project, source, runner,
                          args.fetcher, args.out, args.id, frontend=frontend)
        finally:
            source.close()
            if frontend is not None:
                frontend.close()
    except Exception as exc:  # noqa: BLE001 — never print driver messages: they can carry credentials or values
        print(f"difftest failed: {type(exc).__name__}: {exc if isinstance(exc, (ValueError, FileNotFoundError)) else ''}",
              file=sys.stderr)
        return 1
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    evidence = Path("reports/09_verification/sql-migration") / f"difftest-{stamp}.json"
    (project / evidence).parent.mkdir(parents=True, exist_ok=True)
    (project / evidence).write_text(json.dumps({"schema_version": 1, "method": "difftest", "fetcher": args.fetcher,
                                                "environment": config["environment"], "module_sha256": module,
                                                "results": results}, indent=2) + "\n")
    if args.record:
        (project / MANIFEST_PATH).write_text(
            json.dumps(common.record(manifest, results, evidence.as_posix(), module), indent=2, ensure_ascii=False) + "\n")
    counts = {}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    print(f"difftest {counts} -> {evidence}")
    return 1 if counts.get("fail") else 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
