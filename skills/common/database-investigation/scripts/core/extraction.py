"""Connections for the migrate-* schema extractors, opened through the adapter layer.

The extractors read a whole catalogue, so they cannot go through `Port.query` (one registered
SELECT with a row limit). They do share everything that makes a connection safe: the production
refusal of `target_guard`, and the adapter's `connect` — verified TLS off loopback, a read-only
session, a server-side statement deadline. No extractor opens a connection of its own, and none
starts a client program with the password on its command line.

    port = open_port("mysql", host=..., port=..., user=..., password=..., database=...)
    names, rows = fetch("mysql", port, "SELECT ...")
"""
import atexit
import importlib

from core.target_guard import InsecureTransport, is_local, require_non_production

PRODUCTS = ("mysql", "postgresql", "oracle")
_open = {}


class DriverMissing(RuntimeError):
    """The Python driver the adapter needs is not installed."""


DRIVERS = {"mysql": "pymysql", "postgresql": "psycopg[binary]", "oracle": "oracledb"}


def connection_settings(product, *, host, port, user, password, database=None, service=None,
                        tls_ca=None, allow_production=False, wallet_location=None,
                        wallet_password=None, timeout=300):
    """The adapter configuration for one extractor run, or a refusal.

    Plaintext is for loopback only. A remote MySQL or PostgreSQL host needs the CA certificate
    that verifies it; a remote Oracle host is reached over TCPS (the wallet is optional when the
    system trust store verifies the server). `allow_production` must be the boolean True.
    """
    if product not in PRODUCTS:
        raise ValueError("unknown database product")
    production = require_non_production(host, allow_production)
    plaintext = is_local(host) and not tls_ca
    if not plaintext and not tls_ca and product != "oracle":
        raise InsecureTransport("a remote %s host needs a CA certificate" % product)
    return {
        "host": host, "port": int(port), "user": user, "password": password or "",
        "database": database, "service": service, "tls_ca": tls_ca or None,
        "wallet_location": wallet_location or None, "wallet_password": wallet_password or None,
        "plaintext": plaintext, "production": production, "io_timeout": int(timeout),
    }


def open_port(product, **settings):
    """One shared read-only connection per target for the life of the process."""
    config = connection_settings(product, **settings)
    key = (product, config["host"], config["port"], config["user"], config["database"], config["service"])
    if key in _open:
        return _open[key]
    adapter = importlib.import_module("adapters." + product)
    try:
        port = adapter.connect(config)
    except ModuleNotFoundError as missing:
        raise DriverMissing("%s is not installed: pip install '%s'" % (missing.name, DRIVERS[product])) from None
    port.query_timeout = config["io_timeout"]
    port.configure(port.connection, config["io_timeout"])
    _open[key] = port
    return port


def close_all():
    while _open:
        _, port = _open.popitem()
        try:
            port.close()
        except Exception:  # nosec B110 - closing at exit; nothing to report to
            pass


atexit.register(close_all)


def _oracle_text(value):
    if value is None:
        return None
    if hasattr(value, "read"):
        value = value.read()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, bytes):
        return value.hex().upper()
    text = str(value).strip()
    return text if text else None


def fetch(product, port, sql):
    """(column names, rows) of one statement, as the extractors' parsers used to deliver them.

    PostgreSQL and Oracle values are text or None, which is what the catalogue collectors were
    written against when they read the output of psql and SQL*Plus; MySQL values keep the
    driver's types. A value may hold `|` or a line break: nothing is parsed out of printed text.
    """
    conn = port.connection
    if product == "postgresql":
        from psycopg import pq
        result = conn.pgconn.exec_(sql.encode("utf-8"))
        if result.status not in (pq.ExecStatus.TUPLES_OK, pq.ExecStatus.COMMAND_OK):
            raise RuntimeError((result.error_message or b"query failed").decode("utf-8", "replace").strip())
        names = [result.fname(i).decode("utf-8") for i in range(result.nfields)]
        rows = []
        for r in range(result.ntuples):
            row = []
            for c in range(result.nfields):
                raw = result.get_value(r, c)
                row.append(None if raw is None else raw.decode("utf-8", "replace"))
            rows.append(row)
        return names, rows
    statement = sql.strip()
    if product == "oracle":
        statement = statement.rstrip(";").rstrip()
    cursor = conn.cursor()
    try:
        cursor.execute(statement)
        if cursor.description is None:
            return [], []
        names = [d[0] for d in cursor.description]
        rows = [list(r) for r in cursor.fetchall()]
    finally:
        cursor.close()
    if product == "oracle":
        rows = [[_oracle_text(v) for v in r] for r in rows]
    return names, rows
