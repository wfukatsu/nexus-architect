#!/usr/bin/env python3
"""The host checks shared by the live investigation and the migrate-* extractors."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from core import target_guard as G
from core.connection import connection_config


class ProductionTests(unittest.TestCase):
    def test_a_production_name_segment_is_recognised(self):
        for host in ("db.prod.example.internal", "orders-prod-1.example.com", "PRD-db01", "prod2.example.com",
                     "db_production.example.com", "prod"):
            self.assertIsNotNone(G.production_reason(host, {}), host)

    def test_a_name_that_only_contains_the_letters_is_not(self):
        for host in ("product-db.example.com", "reproduce.example.com", "staging.example.com", "10.0.0.5",
                     "localhost", "127.0.0.1"):
            self.assertIsNone(G.production_reason(host, {}), host)

    def test_listed_hosts_are_production_whatever_their_name(self):
        env = {"NEXUS_PRODUCTION_HOSTS": "db-main-*.example.internal, 10.20.*"}
        self.assertIsNotNone(G.production_reason("db-main-3.example.internal", env))
        self.assertIsNotNone(G.production_reason("10.20.4.9", env))
        self.assertIsNone(G.production_reason("db-test-3.example.internal", env))
        self.assertIsNotNone(G.production_reason("localhost", {"NEXUS_PRODUCTION_HOSTS": "localhost"}))

    def test_only_the_boolean_true_acknowledges(self):
        for value in (False, None, "true", 1, "yes"):
            with self.assertRaises(G.ProductionTarget):
                G.require_non_production("db.prod.example.com", value, {})
        self.assertIsNotNone(G.require_non_production("db.prod.example.com", True, {}))
        self.assertIsNone(G.require_non_production("db.test.example.com", False, {}))

    def test_the_refusal_does_not_repeat_the_host(self):
        try:
            G.require_non_production("secret-prod.example.com", False, {})
        except G.ProductionTarget as refusal:
            self.assertNotIn("secret", str(refusal))

    def test_truthy_reads_an_environment_value(self):
        self.assertTrue(G.truthy("true") and G.truthy(" TRUE "))
        self.assertFalse(G.truthy("1") or G.truthy(None) or G.truthy("yes"))


class ProfileTests(unittest.TestCase):
    def config(self, host, **profile):
        env = {"T_HOST": host, "T_PORT": "5432", "T_USER": "reader"}
        saved = {k: os.environ.get(k) for k in list(env) + ["NEXUS_PRODUCTION_HOSTS"]}
        os.environ.update(env)
        os.environ.pop("NEXUS_PRODUCTION_HOSTS", None)
        try:
            return connection_config(dict({"product": "postgresql", "host_env": "T_HOST", "port_env": "T_PORT",
                                           "user_env": "T_USER"}, **profile))
        finally:
            for key, value in saved.items():
                os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)

    def test_a_production_host_is_refused_before_any_connection(self):
        with self.assertRaises(G.ProductionTarget):
            self.config("db.prod.example.com")

    def test_an_environment_label_is_still_not_accepted(self):
        with self.assertRaises(ValueError):
            self.config("db.test.example.com", environment="staging")

    def test_acknowledged_production_goes_ahead_and_is_marked(self):
        self.assertIsNotNone(self.config("db.prod.example.com", allow_production=True)["production"])
        self.assertIsNone(self.config("db.test.example.com")["production"])
        with self.assertRaises(G.ProductionTarget):
            self.config("db.prod.example.com", allow_production="true")

    def test_the_connection_module_loads_by_file_path_without_the_scripts_directory(self):
        # The SQL migration verifier loads connection.py this way; its suites need sqlglot, so this
        # is the check that runs everywhere.
        code = ("import importlib.util, sys; "
                "spec = importlib.util.spec_from_file_location('c', sys.argv[1]); "
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                "print(m.require_non_production('db.test.example.com', False))")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(SCRIPTS / "core" / "connection.py")],
                           capture_output=True, text=True, cwd=tempfile.gettempdir())
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "None"), r.stderr)

    def test_the_cli_names_the_refusal_and_not_the_host(self):
        with tempfile.TemporaryDirectory() as d:
            profile = Path(d) / "profile.json"
            profile.write_text(json.dumps({"product": "postgresql", "schema": "app", "target_id": "t",
                                           "expected_version": "16", "host_env": "T_HOST", "port_env": "T_PORT",
                                           "user_env": "T_USER"}))
            env = dict(os.environ, T_HOST="hidden-prod.example.com", T_PORT="5432", T_USER="reader")
            r = subprocess.run([sys.executable, str(SCRIPTS / "investigate.py"), "live", "--profile", str(profile),
                                "--output-root", d], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertIn("recognised as production", r.stderr)
            self.assertNotIn("hidden", r.stderr + r.stdout)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["profile.json"])


class TransportTests(unittest.TestCase):
    def test_mysql_off_loopback_needs_a_ca_and_verifies_identity(self):
        with self.assertRaises(G.InsecureTransport):
            G.mysql_connector_tls("db.test.example.com", None)
        tls = G.mysql_connector_tls("db.test.example.com", "/ca.pem")
        self.assertEqual((tls["ssl_ca"], tls["ssl_verify_cert"], tls["ssl_verify_identity"], tls["ssl_disabled"]),
                         ("/ca.pem", True, True, False))
        self.assertEqual(G.mysql_connector_tls("localhost", None), {})

    def test_psql_is_read_only_everywhere_and_verified_off_loopback(self):
        self.assertEqual(G.psql_environment("127.0.0.1", None), {"PGOPTIONS": "-c default_transaction_read_only=on"})
        with self.assertRaises(G.InsecureTransport):
            G.psql_environment("db.test.example.com", "")
        env = G.psql_environment("db.test.example.com", "/ca.pem")
        self.assertEqual((env["PGSSLMODE"], env["PGSSLROOTCERT"]), ("verify-full", "/ca.pem"))
        self.assertIn("default_transaction_read_only=on", env["PGOPTIONS"])


class ExtractorTests(unittest.TestCase):
    """The extractors need their drivers to import, so their wiring is read from the source."""
    def source(self, rel):
        text = (ROOT / rel).read_text()
        ast.parse(text)
        return text

    def test_the_mysql_extractor_checks_the_host_and_opens_a_read_only_tls_session(self):
        text = self.source("skills/migrate-mysql/analyze-mysql-schema/scripts/mysql_db_extractor.py")
        body = text.split("def get_connection(", 1)[1].split("\ndef ", 1)[0]
        self.assertLess(body.index("require_non_production"), body.index("mysql.connector.connect("))
        self.assertLess(body.index("mysql_connector_tls"), body.index("mysql.connector.connect("))
        self.assertIn("**tls", body)
        self.assertIn("SET SESSION TRANSACTION READ ONLY", body)

    def test_every_psql_call_uses_the_guarded_environment(self):
        text = self.source("skills/migrate-postgresql/analyze-postgresql-schema/scripts/postgresql_db_extractor.py")
        self.assertEqual(text.count("env['PGPASSWORD']"), 1)
        self.assertEqual(text.count("subprocess.run("), text.count("env = psql_env(config)") + text.count("--version"))
        helper = text.split("def psql_env(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("require_non_production", helper)
        self.assertIn("psql_environment", helper)

    def test_the_oracle_extractor_checks_the_host_and_reads_only(self):
        text = self.source("skills/migrate-oracle/analyze-oracle-schema/scripts/oracle_db_extractor.py")
        body = text.split("def execute_sqlplus(", 1)[1].split("\ndef ", 1)[0]
        self.assertLess(body.index("require_non_production"), body.index("subprocess.run("))
        self.assertIn("SET TRANSACTION READ ONLY;", body)

    def test_the_guard_resolves_from_each_extractor(self):
        for rel in ("skills/migrate-mysql/analyze-mysql-schema/scripts/mysql_db_extractor.py",
                    "skills/migrate-postgresql/analyze-postgresql-schema/scripts/postgresql_db_extractor.py",
                    "skills/migrate-oracle/analyze-oracle-schema/scripts/oracle_db_extractor.py"):
            scripts = (ROOT / rel).resolve().parents[3] / "common" / "database-investigation" / "scripts"
            self.assertTrue((scripts / "core" / "target_guard.py").exists(), rel)


if __name__ == "__main__":
    unittest.main()
