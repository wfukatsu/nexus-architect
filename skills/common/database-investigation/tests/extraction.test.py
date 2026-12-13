#!/usr/bin/env python3
"""The migrate-* schema extractors connect through the adapter layer, and only through it.

Offline: stand-in driver modules record what the adapters ask of them, so the extractors are
imported and run for real without a database or an installed driver.
"""
import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

EXTRACTORS = {
    "mysql": "skills/architect/migration/migrate-mysql/analyze-mysql-schema/scripts/mysql_db_extractor.py",
    "postgresql": "skills/architect/migration/migrate-postgresql/analyze-postgresql-schema/scripts/postgresql_db_extractor.py",
    "oracle": "skills/architect/migration/migrate-oracle/analyze-oracle-schema/scripts/oracle_db_extractor.py",
}
CALLS = []          # (driver, connect kwargs)
STATEMENTS = []     # (driver, sql)
RESULT = {"names": ["TABLE_NAME", "NOTE"], "rows": [("orders", "a | b\nsecond line")]}


class FakeCursor:
    def __init__(self, driver, as_dict=False):
        self.driver, self.as_dict, self.description = driver, as_dict, None

    def execute(self, sql, params=None):
        STATEMENTS.append((self.driver, sql))
        self.description = None if sql.upper().startswith("SET ") else [(n,) for n in RESULT["names"]]

    def fetchall(self):
        if self.as_dict:
            return [dict(zip(RESULT["names"], r)) for r in RESULT["rows"]]
        return list(RESULT["rows"])

    def fetchone(self):
        return RESULT["rows"][0]

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeResult:
    status = "TUPLES_OK"
    error_message = b""
    nfields = 2
    ntuples = 1

    def fname(self, i):
        return RESULT["names"][i].lower().encode()

    def get_value(self, r, c):
        value = RESULT["rows"][r][c]
        return None if value is None else value.encode()


class FakePgConn:
    def exec_(self, sql):
        STATEMENTS.append(("psycopg", sql.decode()))
        return FakeResult()


class FakeConnection:
    def __init__(self, driver):
        self.driver, self.pgconn, self.call_timeout, self.closed = driver, FakePgConn(), None, False

    def cursor(self, cls=None):
        return FakeCursor(self.driver, as_dict=(cls == "dict"))

    def close(self):
        self.closed = True


def install_fakes():
    def connector(driver):
        def connect(**kwargs):
            CALLS.append((driver, kwargs))
            return FakeConnection(driver)
        return connect

    pymysql = types.ModuleType("pymysql")
    pymysql.connect, pymysql.Error = connector("pymysql"), type("Error", (Exception,), {})
    pymysql.cursors = types.SimpleNamespace(SSCursor="ss", DictCursor="dict", Cursor="plain")
    psycopg = types.ModuleType("psycopg")
    psycopg.connect = connector("psycopg")
    psycopg.pq = types.SimpleNamespace(ExecStatus=types.SimpleNamespace(TUPLES_OK="TUPLES_OK", COMMAND_OK="COMMAND_OK"))
    oracledb = types.ModuleType("oracledb")
    oracledb.connect = connector("oracledb")
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv, dotenv.dotenv_values = (lambda *a, **k: None), (lambda *a, **k: {})
    sys.modules.update(pymysql=pymysql, psycopg=psycopg, oracledb=oracledb, dotenv=dotenv)


install_fakes()
from core import extraction as X  # noqa: E402
from core.target_guard import InsecureTransport, ProductionTarget  # noqa: E402


def load(product):
    spec = importlib.util.spec_from_file_location("extractor_" + product, ROOT / EXTRACTORS[product])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def config(host, **extra):
    base = {"host": host, "port": "1", "user": "reader", "password": "not-shown", "database": "shop",
            "service": "SVC", "schema": "public"}
    base.update(extra)
    return base


class Base(unittest.TestCase):
    def setUp(self):
        X.close_all()
        CALLS.clear()
        STATEMENTS.clear()
        for name in list(os.environ):
            if name.startswith(("MYSQL_", "POSTGRES_", "ORACLE_", "NEXUS_PRODUCTION")):
                del os.environ[name]


class SettingsTests(Base):
    def test_loopback_is_plaintext_and_a_remote_host_needs_its_certificate(self):
        local = X.connection_settings("mysql", host="127.0.0.1", port="3306", user="u", password="p")
        self.assertTrue(local["plaintext"])
        for product in ("mysql", "postgresql"):
            with self.assertRaises(InsecureTransport):
                X.connection_settings(product, host="db.test.example.com", port=1, user="u", password="p")
            remote = X.connection_settings(product, host="db.test.example.com", port=1, user="u", password="p", tls_ca="/ca.pem")
            self.assertEqual((remote["plaintext"], remote["tls_ca"]), (False, "/ca.pem"))

    def test_a_remote_oracle_host_is_never_plaintext(self):
        remote = X.connection_settings("oracle", host="db.test.example.com", port=1521, user="u", password="p", service="S")
        self.assertFalse(remote["plaintext"])

    def test_a_certificate_on_loopback_turns_verification_on(self):
        self.assertFalse(X.connection_settings("postgresql", host="localhost", port=1, user="u", password="p", tls_ca="/ca.pem")["plaintext"])

    def test_production_is_refused_unless_acknowledged_with_true(self):
        for acknowledged in (False, "true", 1):
            with self.assertRaises(ProductionTarget):
                X.connection_settings("oracle", host="db-prod-1.example.com", port=1, user="u", password="p",
                                      allow_production=acknowledged)
        self.assertIsNotNone(X.connection_settings("oracle", host="db-prod-1.example.com", port=1, user="u",
                                                   password="p", allow_production=True)["production"])

    def test_a_missing_driver_is_named_with_its_install_command(self):
        saved = sys.modules.pop("oracledb")
        sys.modules["oracledb"] = None
        try:
            with self.assertRaises(X.DriverMissing) as raised:
                X.open_port("oracle", host="localhost", port=1, user="u", password="p", service="S")
            self.assertIn("pip install 'oracledb'", str(raised.exception))
        finally:
            sys.modules["oracledb"] = saved

    def test_one_connection_serves_the_whole_run_and_is_closed_at_the_end(self):
        a = X.open_port("postgresql", host="localhost", port=1, user="u", password="p", database="d")
        b = X.open_port("postgresql", host="localhost", port=1, user="u", password="p", database="d")
        self.assertIs(a, b)
        self.assertEqual(len(CALLS), 1)
        X.close_all()
        self.assertTrue(a.connection.closed)

    def test_the_oracle_text_form(self):
        class Lob:
            def read(self):
                return "CREATE TABLE T\n(A NUMBER)"
        self.assertEqual([X._oracle_text(v) for v in (None, 3.0, 0.5, 12, " x ", "", Lob(), b"\x0a\xff")],
                         [None, "3", "0.5", "12", "x", None, "CREATE TABLE T\n(A NUMBER)", "0AFF"])


class MySQLTests(Base):
    def test_a_remote_host_gets_verified_tls_and_a_read_only_session(self):
        m = load("mysql")
        os.environ["MYSQL_SSL_CA"] = "/ca.pem"
        self.assertIsNotNone(m.get_connection(config("db.test.example.com")))
        (driver, kwargs), = CALLS
        self.assertEqual(driver, "pymysql")
        self.assertEqual((kwargs["ssl_ca"], kwargs["ssl_verify_cert"], kwargs["ssl_verify_identity"]), ("/ca.pem", True, True))
        self.assertFalse(kwargs["local_infile"])
        self.assertIn(("pymysql", "SET SESSION TRANSACTION READ ONLY"), STATEMENTS)

    def test_refusals_reach_no_driver(self):
        m = load("mysql")
        self.assertIsNone(m.get_connection(config("db.test.example.com")))
        self.assertIn("CA certificate", m.LAST_CONNECTION_ERROR)
        self.assertIsNone(m.get_connection(config("db-prod-1.example.com")))
        self.assertIn("recognised as production", m.LAST_CONNECTION_ERROR)
        os.environ["MYSQL_ALLOW_PRODUCTION"] = "yes"
        self.assertIsNone(m.get_connection(config("db-prod-1.example.com")))
        self.assertEqual(CALLS, [])

    def test_rows_come_back_as_dictionaries_and_the_connection_stays_shared(self):
        m = load("mysql")
        rows = m.execute_query("SELECT 1", config("localhost"))
        self.assertEqual(rows, [{"TABLE_NAME": "orders", "NOTE": "a | b\nsecond line"}])
        m.execute_query("SELECT 2", config("localhost"))
        self.assertEqual(len(CALLS), 1)


class PostgreSQLTests(Base):
    def test_a_remote_host_gets_verified_tls_and_a_read_only_session(self):
        p = load("postgresql")
        os.environ["POSTGRES_SSL_ROOT_CERT"] = "/ca.pem"
        p.execute_query("SELECT 1", config("db.test.example.com"))
        (driver, kwargs), = CALLS
        self.assertEqual((driver, kwargs["sslmode"], kwargs["sslrootcert"]), ("psycopg", "verify-full", "/ca.pem"))
        self.assertIn("default_transaction_read_only=on", kwargs["options"])

    def test_loopback_without_a_certificate_is_still_read_only(self):
        p = load("postgresql")
        p.execute_query("SELECT 1", config("127.0.0.1"))
        self.assertEqual(CALLS[0][1]["sslmode"], "disable")
        self.assertIn("default_transaction_read_only=on", CALLS[0][1]["options"])

    def test_refusals_reach_no_driver(self):
        p = load("postgresql")
        for host in ("db.test.example.com", "db-prod-1.example.com"):
            with self.assertRaises(Exception) as raised:
                p.execute_query("SELECT 1", config(host))
            self.assertIn("Refusing to connect", str(raised.exception))
        self.assertEqual(CALLS, [])

    def test_a_value_with_a_pipe_or_a_line_break_arrives_whole(self):
        p = load("postgresql")
        self.assertEqual(p.execute_query("SELECT 1", config("localhost")),
                         [{"TABLE_NAME": "orders", "NOTE": "a | b\nsecond line"}])


class OracleTests(Base):
    def test_a_remote_host_is_reached_over_tcps_in_a_read_only_transaction(self):
        o = load("oracle")
        o.execute_query("SELECT USER FROM DUAL;", config("db.test.example.com"))
        (driver, kwargs), = CALLS
        self.assertEqual((driver, kwargs["protocol"], kwargs["ssl_server_dn_match"], kwargs["service_name"]),
                         ("oracledb", "tcps", True, "SVC"))
        self.assertEqual([s for d, s in STATEMENTS], ["SET TRANSACTION READ ONLY", "SELECT USER FROM DUAL"])

    def test_loopback_is_plain_tcp(self):
        o = load("oracle")
        o.execute_query("SELECT 1 FROM DUAL", config("localhost"))
        self.assertEqual(CALLS[0][1]["protocol"], "tcp")

    def test_production_is_refused_before_any_driver_call(self):
        o = load("oracle")
        with self.assertRaises(Exception) as raised:
            o.execute_query("SELECT 1 FROM DUAL", config("db-prod-1.example.com"))
        self.assertIn("recognised as production", str(raised.exception))
        self.assertEqual(CALLS, [])

    def test_the_wallet_password_is_an_environment_reference(self):
        o = load("oracle")
        os.environ.update(ORACLE_WALLET_PASSWORD_ENV="NX_TEST_WALLET_SECRET", NX_TEST_WALLET_SECRET="w")
        try:
            o.execute_query("SELECT 1 FROM DUAL", config("db.test.example.com", wallet_location="/wallet"))
        finally:
            del os.environ["NX_TEST_WALLET_SECRET"]
        self.assertEqual((CALLS[0][1]["wallet_location"], CALLS[0][1]["wallet_password"]), ("/wallet", "w"))

    def test_catalogue_queries_name_columns_the_dictionary_has(self):
        # Checked against Oracle Free 23 (#309): ALL_TAB_PRIVS and ALL_COL_PRIVS name the owner
        # TABLE_SCHEMA, ALL_CONTEXT has no TYPE, the updatable flags live in ALL_UPDATABLE_COLUMNS,
        # ALL_REFRESH_CHILDREN has INTERVAL and neither REFINT nor START_WITH.
        o = load("oracle")
        seen = []
        o.execute_query = lambda sql, config=None: seen.append(" ".join(sql.split())) or []
        for collect in (o.collect_object_privileges, o.collect_column_privileges, o.collect_directory_privileges,
                        o.collect_contexts, o.collect_view_columns, o.collect_mview_refresh_times,
                        o.collect_cluster_columns):
            collect("SHOP", {})
        privileges, columns, directories, contexts, view_columns, refresh, clusters = seen
        for sql in (privileges, columns, directories):
            self.assertIn("TABLE_SCHEMA = 'SHOP'", sql)
            self.assertNotIn("OWNER = 'SHOP'", sql)
        self.assertNotIn("TYPE", contexts)
        self.assertIn("LEFT JOIN ALL_UPDATABLE_COLUMNS u", view_columns)
        self.assertIn("u.DELETABLE", view_columns)
        self.assertIn("INTERVAL AS REFRESH_INTERVAL", refresh)
        for gone in ("REFINT", "START_WITH"):
            self.assertNotIn(gone, refresh)
        self.assertIn("FROM USER_CLU_COLUMNS", clusters)

    def test_a_missing_view_is_a_note_and_a_rejected_query_a_warning(self):
        import contextlib
        import io
        o = load("oracle")
        o.open_connection = lambda config: object()
        Rejected = type("DatabaseError", (Exception,), {"__module__": "oracledb.exceptions"})

        def said(message):
            def fetch(product, port, sql):
                raise Rejected(message)
            o._extraction = lambda: types.SimpleNamespace(fetch=fetch)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(o.execute_query("SELECT X FROM Y", {}), [])
            return out.getvalue()

        self.assertTrue(said("ORA-00942: table or view does not exist").startswith("Note: not available"))
        self.assertTrue(said('ORA-00904: "OWNER": invalid identifier').startswith("Warning: query rejected"))


class SourceTests(unittest.TestCase):
    def test_no_extractor_starts_a_client_program_or_connects_on_its_own(self):
        for product, rel in EXTRACTORS.items():
            text = (ROOT / rel).read_text()
            for banned in ("subprocess", "mysql.connector", "PGPASSWORD", "sqlplus", "psql", ".connect("):
                self.assertNotIn(banned, text, "%s: %s" % (rel, banned))
            self.assertIn("extraction.open_port(", text, rel)

    def test_the_connection_test_prompts_run_the_extractor(self):
        for product, rel in EXTRACTORS.items():
            prompt = (ROOT / "skills/common/subagents" / product / "0-test-connection.md").read_text()
            self.assertIn(Path(rel).name + '" --test', prompt, product)
            for banned in (".connect(", "sqlplus", "SQLPLUS", "CONNECT "):
                self.assertNotIn(banned, prompt, "%s: %s" % (product, banned))


if __name__ == "__main__":
    unittest.main()
