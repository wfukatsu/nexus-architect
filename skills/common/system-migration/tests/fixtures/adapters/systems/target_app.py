#!/usr/bin/env python3
"""A stand-in target order service for the adapter suite: JSON over HTTP, another schema.

    target_app.py <db> init
    target_app.py <db> serve <port>      (prints the port it bound, then serves on 127.0.0.1)

A file `<db>.defect` holding one of `rounding`, `missing_transition`, `duplicate_event`,
`partial_commit` or `authorization` makes the service misbehave in that way, for the verification
suite to catch. Requests need `Authorization: Bearer $ORDER_TARGET_TOKEN`. Prices and totals are decimal text
rounded half up, states are words, order ids are `PO-<n>`, and placing an order writes an
`OrderPlaced` row to the outbox.
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_DOWN, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, HTTPServer

SCHEMA = """
create table if not exists customer (id text primary key, on_hold integer not null);
create table if not exists product (sku text primary key, price text not null, on_hand integer not null);
create table if not exists purchase_order (seq integer primary key autoincrement, id text, customer_id text, sku text,
                                           quantity integer, state text, total text);
create table if not exists outbox (seq integer primary key autoincrement, type text, order_id text);
"""


def defect(db):
    try:
        with open(db + ".defect", encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        if self.headers.get("Authorization") == "Bearer " + os.environ.get("ORDER_TARGET_TOKEN", ""):
            return True
        self.reply(401, {"code": "UNAUTHENTICATED"})
        return False

    def do_GET(self):
        if not self.authorized():
            return
        db = sqlite3.connect(self.server.db)
        if self.path == "/admin/outbox":
            rows = db.execute("select type, order_id from outbox order by seq").fetchall()
            return self.reply(200, {"events": [{"type": t, "orderId": o} for t, o in rows]})
        self.reply(404, {"code": "NOT_FOUND"})

    def do_POST(self):
        if not self.authorized():
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        db = sqlite3.connect(self.server.db)
        broken = defect(self.server.db)
        if self.path == "/orders":
            hold = db.execute("select on_hold from customer where id = ?", (body["customerId"],)).fetchone()
            if hold is None:
                return self.reply(404, {"code": "UNKNOWN_CUSTOMER"})
            if hold[0] and broken != "authorization":
                return self.reply(409, {"code": "CREDIT_HOLD"})
            price, on_hand = db.execute("select price, on_hand from product where sku = ?", (body["sku"],)).fetchone()
            if on_hand < body["quantity"]:
                if broken == "partial_commit":  # the order row is written before the stock check fails
                    db.execute("insert into purchase_order (id, customer_id, sku, quantity, state, total) "
                               "values ('PO-X', ?, ?, ?, 'PLACED', '0')", (body["customerId"], body["sku"], body["quantity"]))
                    db.commit()
                return self.reply(409, {"code": "INSUFFICIENT_STOCK"})
            total = (Decimal(price) * body["quantity"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_DOWN if broken == "rounding" else ROUND_HALF_UP)
            cursor = db.execute("insert into purchase_order (customer_id, sku, quantity, state, total) "
                                "values (?, ?, ?, 'PLACED', ?)", (body["customerId"], body["sku"], body["quantity"], str(total)))
            order_id = "PO-%d" % cursor.lastrowid
            db.execute("update purchase_order set id = ? where seq = ?", (order_id, cursor.lastrowid))
            db.execute("update product set on_hand = on_hand - ? where sku = ?", (body["quantity"], body["sku"]))
            for _ in range(2 if broken == "duplicate_event" else 1):
                db.execute("insert into outbox (type, order_id) values ('OrderPlaced', ?)", (order_id,))
            db.commit()
            return self.reply(201, {"id": order_id, "total": str(total), "_links": {"self": "/orders/" + order_id}})
        if self.path.startswith("/orders/") and self.path.endswith("/cancel"):
            order_id = self.path.split("/")[2]
            row = db.execute("select sku, quantity, state from purchase_order where id = ?", (order_id,)).fetchone()
            if row is None or row[2] != "PLACED":
                return self.reply(409, {"code": "NOT_CANCELLABLE"})
            if broken != "missing_transition":
                db.execute("update purchase_order set state = 'CANCELLED' where id = ?", (order_id,))
            db.execute("update product set on_hand = on_hand + ? where sku = ?", (row[1], row[0]))
            db.commit()
            return self.reply(200, {"id": order_id, "state": "CANCELLED"})
        self.reply(404, {"code": "NOT_FOUND"})


def main(argv):
    if argv[1] == "init":
        db = sqlite3.connect(argv[0])
        db.executescript(SCHEMA)
        db.commit()
        return 0
    server = HTTPServer(("127.0.0.1", int(argv[2])), Handler)
    server.db = argv[0]
    print(server.server_address[1], flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
