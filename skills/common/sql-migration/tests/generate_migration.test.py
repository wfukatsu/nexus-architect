#!/usr/bin/env python3
"""Generating code from the migration manifest: one artifact per route, the full statement text recovered from
the source, and a refusal whenever the manifest no longer describes what the converter and the source say."""
import copy
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

support.require_sqlglot()
import convert_inventory  # noqa: E402
import generate_migration  # noqa: E402
import inventory  # noqa: E402

sys.path.insert(0, str(support.ROOT.parents[2] / "tools" / "lib"))
from sql_migration_manifest import validate_sql_migration_manifest  # noqa: E402

SCRIPT = support.ROOT / "scripts/generate_migration.py"
BASE = Path("reports/03_design/sql-migration")

SQL = textwrap.dedent("""\
    CREATE TABLE orders (customer_id NUMBER(18), order_no NUMBER(18), status VARCHAR2(10), total NUMBER(18),
      PRIMARY KEY (customer_id, order_no));
    CREATE INDEX ix_status ON orders (status);
    CREATE SEQUENCE order_seq START WITH 1;
    SELECT total FROM orders WHERE customer_id = 1 AND order_no = 2 AND status = 'PAID-LITERAL';
    SELECT order_no FROM orders WHERE total > 100;
    SELECT NVL(status, 'SECRET-LITERAL') AS s FROM orders WHERE customer_id = 1;
    SELECT order_no, LEVEL FROM orders START WITH order_no = 1 CONNECT BY PRIOR order_no = customer_id;
    UPDATE orders SET total = total - 1 WHERE customer_id = 1 AND order_no = 2;
    SELECT order_no FROM orders WHERE status = 'X' ORDER BY total;
    INSERT INTO orders (customer_id, order_no, status, total) VALUES (1, order_seq.NEXTVAL, TO_CHAR(SYSDATE, 'YYYY'), 0);
    """)

VERSIONS = {"schema_version": 1, "checked_at": "2026-09-15T00:00:00Z", "confirmed_by_user": True, "entries": [
    {"name": "com.scalar-labs:scalardb", "chosen": "3.19.1"},
    {"name": "com.h2database:h2", "chosen": "2.5.250"},
    {"name": "com.google.code.gson:gson", "chosen": "2.14.0"},
    {"name": "org.junit:junit-bom", "chosen": "5.14.4"},
]}


def by_prefix(inv, prefix):
    return next(s["id"] for s in inv["statements"] if s["sql"].startswith(prefix))


class GenerateMigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "db").mkdir()
        (self.root / "db/schema.sql").write_text(SQL)
        inv = inventory.build(source="oracle", sql_files=[self.root / "db/schema.sql"], project_dir=self.root)
        out = convert_inventory.convert(inv, project_dir=self.root, edition="enterprise_premium", storage="jdbc",
                                        namespace="shop")
        manifest = copy.deepcopy(out["draft"])
        manifest.pop("status")
        manifest.pop("open")
        self.ids = {name: by_prefix(inv, prefix) for name, prefix in {
            "get": "SELECT total", "scan": "SELECT order_no FROM orders WHERE total", "plan": "SELECT NVL",
            "tree": "SELECT order_no, LEVEL", "rmw": "UPDATE orders", "seq": "CREATE SEQUENCE",
            "redesign": "SELECT order_no FROM orders WHERE status", "table": "CREATE TABLE",
            "insert": "INSERT INTO orders"}.items()}
        for entry in manifest["statements"]:
            entry["rationale"] = "decided with the user"
            if entry["id"] == self.ids["scan"]:
                entry["route"] = "core_api"
            if entry["id"] == self.ids["redesign"]:
                entry.update(route="redesign", redesign={"proposal": "index total or keep a summary table"})
            for note in entry.get("app_side", {}).get("semantics", []):
                note["handling"] = "Hierarchy.connectBy"
        self.manifest = manifest
        for rel, data in ((BASE / "sql-inventory.json", inv), (BASE / "schema.json", out["schema"]),
                          (BASE / "sql-migration-manifest.json", manifest), (Path("work/version-decisions.json"), VERSIONS)):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(json.dumps(data))
        self.assertEqual(validate_sql_migration_manifest(manifest, inventory=inv, schema=out["schema"]), [])
        self.out = self.root / "generated/sql-migration/shop"

    def tearDown(self):
        self.tmp.cleanup()

    def generate(self, **kw):
        options = dict(project_dir=self.root, out_dir=self.out, package="com.example.shop.migration")
        options.update(kw)
        return generate_migration.generate(**options)

    def rewrite(self, rel, mutate):
        path = self.root / rel
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data))

    def java(self, rel):
        return (self.out / "src/main/java/com/example/shop/migration" / rel).read_text()

    def test_regeneration_keeps_hand_written_code(self):
        self.generate()
        stub = next(p for p in sorted(self.out.rglob("*.java"))
                    if "com/scalar/migrate" not in p.as_posix() and "Sqm" in p.name)
        stub.write_text(stub.read_text(encoding="utf-8") + "\n// implemented by hand\n", encoding="utf-8")
        added = self.out / "src/test/resources/golden/mine.json"
        added.parent.mkdir(parents=True, exist_ok=True)
        added.write_text("{}", encoding="utf-8")
        summary = self.generate()
        self.assertIn("// implemented by hand", stub.read_text(encoding="utf-8"))
        self.assertTrue(added.is_file())
        self.assertIn(stub.relative_to(self.out).as_posix(), summary["kept_hand_written"])
        self.assertEqual(summary["superseded_hand_written"], [])
        again = self.generate()  # still theirs on the next run
        self.assertIn("// implemented by hand", stub.read_text(encoding="utf-8"))
        self.assertIn(stub.relative_to(self.out).as_posix(), again["kept_hand_written"])

    def test_a_module_from_before_the_file_record_loses_nothing(self):
        self.generate()
        marker = self.out / generate_migration.MARKER
        record = json.loads(marker.read_text(encoding="utf-8"))
        record.pop("files")
        marker.write_text(json.dumps(record), encoding="utf-8")
        stub = next(p for p in sorted(self.out.rglob("*.java"))
                    if "com/scalar/migrate" not in p.as_posix() and "Sqm" in p.name)
        stub.write_text("// only copy of an implementation\n", encoding="utf-8")
        summary = self.generate()
        self.assertEqual(len(summary["superseded_hand_written"]), 1)
        aside = self.root / summary["superseded_hand_written"][0]
        self.assertEqual(aside.read_text(encoding="utf-8"), "// only copy of an implementation\n")

    def test_scalardb_sql_statements_carry_the_full_converted_text(self):
        self.generate()
        sid = self.ids["get"]
        sql = (self.out / f"src/main/resources/sql/{sid}.sql").read_text()
        self.assertIn("'PAID-LITERAL'", sql)
        constants = self.java("ScalarDbSqlStatements.java")
        self.assertIn(sid.replace("-", "_") + " =", constants)
        self.assertIn("PAID-LITERAL", constants)

    def test_plans_are_written_whole_and_run_through_one_executor(self):
        self.generate()
        plan = json.loads((self.out / f"src/main/resources/plans/{self.ids['plan']}.plan.json").read_text())
        self.assertIn("'SECRET-LITERAL'", plan["residual"]["java"]["sql"])
        executor = self.java("MigrationPlans.java")
        self.assertIn(f'"{self.ids["plan"]}"', executor)
        self.assertIn("fetcher.begin()", executor)

    def test_plans_and_statements_keep_the_target_namespace(self):
        self.generate()
        plan = json.loads((self.out / f"src/main/resources/plans/{self.ids['plan']}.plan.json").read_text())
        self.assertEqual({f["namespace"] for f in plan["fetch"]}, {"shop"})

    def test_a_plan_without_a_namespace_refuses_generation(self):
        self.rewrite(BASE / "schema.json", lambda s: s.update({"orders": s.pop("shop.orders")}))
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn(f"{self.ids['plan']}: the plan fetches orders without a namespace", str(refused.exception))

    def test_a_write_that_needs_ids_and_the_clock_gets_a_write_skeleton_with_both(self):
        self.generate()
        stem = self.ids["insert"].replace("-", "").capitalize()
        write = self.java(f"appside/{stem}Write.java")
        self.assertIn("LongSupplier", write)
        self.assertIn("Clock", write)
        self.assertFalse((self.out / f"src/main/java/com/example/shop/migration/appside/{stem}IdGenerator.java").exists())
        self.assertTrue((self.out / "src/main/java/com/example/shop/migration/appside"
                         / f"{self.ids['seq'].replace('-', '').capitalize()}IdGenerator.java").is_file())

    def test_a_read_that_takes_parameters_gets_them_in_its_skeleton(self):
        tree = self.ids["tree"]
        self.rewrite(BASE / "sql-inventory.json",
                     lambda inv: next(s for s in inv["statements"] if s["id"] == tree).update(binds=["root", "root"]))
        self.generate()
        query = self.java(f"appside/{tree.replace('-', '').capitalize()}Query.java")
        self.assertIn("run(Map<String, List<Map<String, Object>>> tables, Map<String, Object> params)", query)
        self.assertIn("Parameters: root", query)
        self.assertIn("return run(tables, Map.of());", query)

    def test_parameter_names_come_from_binds_and_substitutions(self):
        self.assertEqual(generate_migration.query_params({"binds": ["status", "?", "status"], "sql": "ORDER BY ${column}"}),
                         ["status", "p2", "column"])
        self.assertEqual(generate_migration.query_params({"binds": [], "sql": "SELECT 1"}), [])

    def test_core_api_statements_become_an_interface_to_implement(self):
        self.generate()
        interface = self.java("CoreApiStatements.java")
        self.assertIn("interface CoreApiStatements", interface)
        self.assertIn(self.ids["scan"].replace("-", "").lower() + "(", interface)

    def test_application_side_work_is_a_skeleton_with_its_semantics_and_a_golden_frame(self):
        self.generate()
        tree = self.ids["tree"].replace("-", "").capitalize()
        query = self.java(f"appside/{tree}Query.java")
        self.assertIn("implements AppSideQuery", query)
        self.assertIn("UnsupportedOperationException", query)
        self.assertIn("Hierarchy.connectBy", query)
        golden = (self.out / f"src/test/java/com/example/shop/migration/appside/{tree}QueryGoldenTest.java").read_text()
        self.assertIn("@Disabled", golden)
        rmw = self.java(f"appside/{self.ids['rmw'].replace('-', '').capitalize()}Write.java")
        self.assertIn("DistributedTransactionManager", rmw)
        self.assertIn("commit", rmw)
        self.assertTrue((self.out / "src/main/java/com/example/shop/migration/appside"
                         / f"{self.ids['seq'].replace('-', '').capitalize()}IdGenerator.java").is_file())

    def test_the_module_builds_on_its_own(self):
        self.generate()
        self.assertTrue((self.out / "src/main/java/com/scalar/migrate/runtime/Residual.java").is_file())
        gradle = (self.out / "build.gradle").read_text()
        for version in ("3.19.1", "2.5.250", "2.14.0", "5.14.4"):
            self.assertIn(version, gradle)
        self.assertEqual(json.loads((self.out / "src/main/resources/schema.json").read_text()), json.loads(
            (self.root / BASE / "schema.json").read_text()))

    def test_the_summary_lists_every_statement_and_what_is_left_to_do(self):
        summary = self.generate()
        by_id = {s["id"]: s for s in summary["statements"]}
        self.assertEqual(set(by_id), {s["id"] for s in self.manifest["statements"]})
        self.assertEqual(by_id[self.ids["redesign"]]["generated"], [])
        self.assertIn(self.ids["tree"], summary["requires_implementation"])
        self.assertIn(self.ids["scan"], summary["requires_implementation"])
        self.assertNotIn("SECRET-LITERAL", json.dumps(summary))
        self.assertEqual(json.loads((self.out / "migration-summary.json").read_text()), summary)

    def test_a_regenerated_module_sends_the_proofs_of_the_module_it_replaces_back_to_pending(self):
        first = self.generate()
        self.assertEqual(first["reset_to_pending"], [])
        self.assertRegex(first["module_sha256"], r"^[0-9a-f]{64}$")
        marker = json.loads((self.out / ".sql-migration-generated").read_text())
        self.assertEqual(marker["module_sha256"], first["module_sha256"])
        evidence = "reports/09_verification/sql-migration/unit.txt"
        (self.root / evidence).parent.mkdir(parents=True, exist_ok=True)
        (self.root / evidence).write_text("%s unit tests pass against module %s\n" % (self.ids["get"], first["module_sha256"]))

        def prove(m):
            e = next(e for e in m["statements"] if e["id"] == self.ids["get"])
            e["verification"] = {"status": "verified", "method": "unit", "evidence": evidence,
                                 "test_results": ["build/test-results/test/TEST-Orders.xml"],
                                 "module_sha256": first["module_sha256"]}
        self.rewrite(BASE / "sql-migration-manifest.json", prove)
        same = self.generate()
        self.assertEqual(same["module_sha256"], first["module_sha256"])
        self.assertEqual(same["reset_to_pending"], [])  # the same module: the proof stays

        self.rewrite(Path("work/version-decisions.json"), lambda d: d["entries"][0].update(chosen="3.19.2"))
        changed = self.generate()
        self.assertNotEqual(changed["module_sha256"], first["module_sha256"])
        self.assertEqual(changed["reset_to_pending"], [self.ids["get"]])
        manifest = json.loads((self.root / BASE / "sql-migration-manifest.json").read_text())
        state = next(e for e in manifest["statements"] if e["id"] == self.ids["get"])["verification"]
        self.assertEqual(state, {"status": "pending"})

    def test_a_proof_from_before_fingerprints_does_not_block_regeneration_and_is_reset(self):
        def legacy(m):
            e = next(e for e in m["statements"] if e["id"] == self.ids["get"])
            e["verification"] = {"status": "verified", "method": "unit", "evidence": "gone/unit.txt"}
        self.rewrite(BASE / "sql-migration-manifest.json", legacy)
        summary = self.generate()
        self.assertEqual(summary["reset_to_pending"], [self.ids["get"]])
        manifest = json.loads((self.root / BASE / "sql-migration-manifest.json").read_text())
        state = next(e for e in manifest["statements"] if e["id"] == self.ids["get"])["verification"]
        self.assertEqual(state, {"status": "pending"})

    def keep_native(self, sid, *, versions=True):
        """Route one statement native_jdbc on PostgreSQL and, unless told otherwise, resolve the driver versions."""
        def mutate(m):
            m["target"]["native_jdbc"] = {"engine": "postgresql", "isolation_level": "SNAPSHOT", "database": "shopdb"}
            e = next(e for e in m["statements"] if e["id"] == sid)
            e.update(route="native_jdbc", rationale="the reporting module keeps its native SQL on shopdb")
            e.pop("redesign", None)
            e.pop("app_side", None)
        self.rewrite(BASE / "sql-migration-manifest.json", mutate)
        if versions:
            self.rewrite(Path("work/version-decisions.json"), lambda v: v["entries"].extend([
                {"name": "com.scalar-labs:scalardb-native-jdbc", "chosen": "3.20.0"},
                {"name": "org.postgresql:postgresql", "chosen": "42.7.8"}]))

    def test_a_statement_kept_native_gets_the_connection_template_and_checklist_but_no_java(self):
        sid = self.ids["redesign"]
        self.keep_native(sid)
        summary = self.generate()
        properties = (self.out / "src/main/resources/native-jdbc.properties").read_text()
        self.assertIn("url=jdbc:scalardb-native:postgresql://<host>:5432/shopdb", properties)
        self.assertIn("scalar.db.consensus_commit.isolation_level=SNAPSHOT", properties)
        checklist = (self.out / "NATIVE-JDBC.md").read_text()
        self.assertIn(sid, checklist)
        self.assertIn("scalardb-native-tools setup --grant", checklist)
        self.assertNotIn("'X'", checklist)  # the masked inventory text is not reproduced, let alone literals
        gradle = (self.out / "build.gradle").read_text()
        self.assertIn("com.scalar-labs:scalardb-native-jdbc:3.20.0", gradle)
        self.assertIn("org.postgresql:postgresql:42.7.8", gradle)
        self.assertEqual(summary["kept_native"], [sid])
        self.assertNotIn(sid, summary["requires_implementation"])
        self.assertNotIn(sid, summary["not_generated"])
        by_id = {s["id"]: s for s in summary["statements"]}
        self.assertEqual(by_id[sid]["generated"], ["src/main/resources/native-jdbc.properties", "NATIVE-JDBC.md"])
        self.assertFalse(list((self.out / "src/main/java/com/example/shop/migration").rglob(f"*{sid.replace('-', '')}*")))

    def through_postgres(self, *names, deployment="cluster", versions=True, rewrite="transpiled"):
        """Route statements postgres_sql (the fixture's source is Oracle, so the rewrite is declared)."""
        sids = [self.ids[n] for n in names]

        def mutate(m):
            m["target"]["postgres"] = {"deployment": deployment, "database": "shop"}
            for e in m["statements"]:
                if e["id"] in sids:
                    e.update(route="postgres_sql", rationale="runs in the frontend")
                    if rewrite:
                        e["postgres_sql"] = {"rewrite": rewrite}
                    for key in ("redesign", "app_side", "plan"):
                        e.pop(key, None)
        self.rewrite(BASE / "sql-migration-manifest.json", mutate)
        if versions:
            self.rewrite(Path("work/version-decisions.json"), lambda v: v["entries"].append(
                {"name": "org.postgresql:postgresql", "chosen": "42.7.8"}))
        return sids

    def test_a_statement_through_the_postgres_frontend_ships_as_postgresql_sql(self):
        plan, redesign = self.through_postgres("plan", "redesign")
        summary = self.generate()
        sql = (self.out / f"src/main/resources/postgres/{plan}.sql").read_text()
        self.assertIn("COALESCE(status, 'SECRET-LITERAL')", sql)   # Oracle's NVL, rewritten
        self.assertNotIn("NVL", sql)
        self.assertTrue(sql.rstrip().endswith(";"))
        self.assertEqual(summary["postgres_sql"], [plan, redesign])
        self.assertEqual(summary["postgres_sql_transpiled"], [plan, redesign])
        self.assertNotIn(plan, summary["requires_implementation"])
        by_id = {s["id"]: s for s in summary["statements"]}
        self.assertEqual(by_id[plan]["generated"], [f"src/main/resources/postgres/{plan}.sql",
                                                    "src/main/resources/postgres-frontend.properties", "POSTGRES-SQL.md"])
        self.assertFalse((self.out / f"src/main/resources/plans/{plan}.plan.json").exists())
        properties = (self.out / "src/main/resources/postgres-frontend.properties").read_text()
        self.assertIn("url=jdbc:postgresql://<host>:5432/shop?sslmode=verify-full", properties)
        self.assertIn("scalar.db.postgres.enabled=true", properties)
        self.assertIn("scalar.db.cross_partition_scan.enabled=true", properties)
        checklist = (self.out / "POSTGRES-SQL.md").read_text()
        self.assertIn(f"### {plan}", checklist)
        self.assertIn("**transpiled** from the source dialect", checklist)
        self.assertIn("text is compared in byte order", checklist)       # the ORDER BY statement
        self.assertIn("Retry the whole transaction on SQLSTATE `40001`", checklist)
        self.assertNotIn("SECRET-LITERAL", checklist)                    # no statement text, let alone literals
        self.assertIn("org.postgresql:postgresql:42.7.8", (self.out / "build.gradle").read_text())

    def test_the_standalone_form_says_it_has_no_authentication(self):
        self.through_postgres("plan", deployment="standalone")
        self.generate()
        properties = (self.out / "src/main/resources/postgres-frontend.properties").read_text()
        self.assertIn("scalar.db.postgres.listen_address=127.0.0.1", properties)
        self.assertNotIn("scalar.db.postgres.enabled", properties)
        self.assertNotIn("sslmode", properties)
        self.assertIn("**no authentication and no TLS**", (self.out / "POSTGRES-SQL.md").read_text())

    def test_what_the_frontend_does_differently_is_listed_per_statement(self):
        cautions = generate_migration._postgres_cautions
        self.assertTrue(any("takes no lock" in c for c in cautions("SELECT total FROM orders WHERE order_no = 1 FOR UPDATE")))
        self.assertTrue(any("3.20.2" in c for c in cautions(
            "MERGE INTO orders o USING staging s ON o.order_no = s.order_no WHEN MATCHED THEN UPDATE SET total = s.total")))
        self.assertTrue(any("key columns first" in c for c in cautions("SELECT * FROM orders WHERE customer_id = 1")))
        self.assertTrue(any("without a column list" in c for c in cautions("INSERT INTO orders VALUES (1, 2, 'x', 0)")))
        self.assertFalse(any("without a column list" in c for c in cautions("INSERT INTO orders (customer_id) VALUES (1)")))
        self.assertTrue(any("54000" in c for c in cautions("SELECT status, count(*) FROM orders GROUP BY status")))
        self.assertEqual(cautions("SELECT total FROM orders WHERE customer_id = 1 AND order_no = 2"), [])

    def test_a_statement_sqlglot_cannot_rewrite_refuses_generation(self):
        self.through_postgres("plan")
        original = generate_migration._postgres_text

        def two(entry, stmt, text, dialect):
            import sqlglot
            real = sqlglot.transpile
            sqlglot.transpile = lambda *a, **k: ["SELECT 1", "SELECT 2"]
            try:
                return original(entry, stmt, text, dialect)
            finally:
                sqlglot.transpile = real
        generate_migration._postgres_text = two
        try:
            with self.assertRaises(generate_migration.GateFailure) as refused:
                self.generate()
        finally:
            generate_migration._postgres_text = original
        self.assertIn("rewrites to 2 PostgreSQL statements", str(refused.exception))
        self.assertFalse(self.out.exists())

    def test_the_postgres_route_without_the_driver_version_refuses_generation(self):
        self.through_postgres("plan", versions=False)
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn("org.postgresql:postgresql", str(refused.exception))
        self.assertFalse(self.out.exists())

    def test_a_native_route_without_its_driver_versions_refuses_generation(self):
        self.keep_native(self.ids["redesign"], versions=False)
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn("com.scalar-labs:scalardb-native-jdbc", str(refused.exception))
        self.assertIn("org.postgresql:postgresql", str(refused.exception))
        self.assertFalse(self.out.exists())

    def test_a_verdict_the_converter_no_longer_gives_refuses_generation(self):
        self.rewrite(BASE / "sql-migration-manifest.json", lambda m: next(
            e for e in m["statements"] if e["id"] == self.ids["get"])["converter"].update(status="WARN"))
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn(f"{self.ids['get']}: the converter now says OK, the manifest recorded WARN", str(refused.exception))
        self.assertFalse(self.out.exists())

    def test_a_changed_source_refuses_generation(self):
        (self.root / "db/schema.sql").write_text(SQL.replace("SECRET-LITERAL", "CHANGED"))
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn(f"{self.ids['plan']}: source changed", str(refused.exception))

    def test_an_invalid_manifest_refuses_generation(self):
        self.rewrite(BASE / "sql-migration-manifest.json", lambda m: m["statements"].pop())
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn("manifest is not valid", str(refused.exception))

    def test_an_unresolved_dependency_version_refuses_generation(self):
        self.rewrite(Path("work/version-decisions.json"), lambda v: v["entries"].pop(1))
        with self.assertRaises(generate_migration.GateFailure) as refused:
            self.generate()
        self.assertIn("com.h2database:h2", str(refused.exception))

    def test_a_directory_the_generator_does_not_own_is_never_overwritten(self):
        self.out.mkdir(parents=True)
        (self.out / "handwritten.txt").write_text("keep me")
        with self.assertRaises(generate_migration.GateFailure):
            self.generate()
        self.assertEqual((self.out / "handwritten.txt").read_text(), "keep me")
        self.out.joinpath("handwritten.txt").unlink()
        self.generate()
        (self.out / "src/main/resources/sql/stale.sql").write_text("-- left over")
        self.generate()  # its own earlier output is replaced, not merged
        self.assertFalse((self.out / "src/main/resources/sql/stale.sql").exists())

    def test_cli_exit_codes(self):
        args = [sys.executable, str(SCRIPT), "--project-dir", str(self.root), "--out", str(self.out),
                "--package", "com.example.shop.migration"]
        ok = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.rewrite(BASE / "sql-migration-manifest.json", lambda m: m["statements"].pop())
        refused = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("manifest is not valid", refused.stderr)


if __name__ == "__main__":
    unittest.main()
