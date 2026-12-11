#!/usr/bin/env python3
"""The rearchitected shop: an order service, an inventory service and a payment service, each with
its own database, behind one HTTP listener on loopback.

    services.py <data_dir> init
    services.py <data_dir> serve <port>          (port 0 picks one; the port is printed)

    POST /v2/orders                  {"customerId", "sku", "quantity", "businessDay", "cardNumber"?}
    POST /v2/orders/<id>/cancellation
    POST /v2/jobs/expire-unpaid      {"businessDay"}
    GET  /v2/admin/outbox

Placing an order is a saga across the three databases: reserve stock, create the order, capture the
payment; a refused card releases the stock and removes the order. There is no transaction that
spans the services.

A file `<data_dir>/defect` holding one of DEFECTS switches on a seeded fault, for the migration
evaluation in ../README.md. Nothing here reaches a network beyond 127.0.0.1.
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, HTTPServer

SCHEMAS = {
    "orders": """
        create table if not exists customer (id text primary key, blocked integer not null);
        create table if not exists purchase_order (seq integer primary key autoincrement, id text, customer_id text,
            sku text, quantity integer, state text, total text, business_day integer);
        create table if not exists outbox (seq integer primary key autoincrement, type text, order_id text);""",
    "inventory": "create table if not exists stock_level (sku text primary key, price text not null, available integer not null);",
    "payments": "create table if not exists payment (seq integer primary key autoincrement, order_id text, amount text, state text);",
}
DEFECTS = ("tax_truncated", "no_compensation", "double_capture", "expiry_boundary", "cancel_without_refund",
           "blocked_customer_served", "cancel_event_lost", "oversell", "expire_without_restock", "extra_link")
TAX = Decimal("1.1")
HOLD_DAYS = 3


def connect(data_dir, name):
    return sqlite3.connect(os.path.join(data_dir, name + ".db"))


def defect(data_dir):
    try:
        with open(os.path.join(data_dir, "defect"), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        return self.headers.get("Authorization") == "Bearer " + os.environ.get("SHOP_TARGET_TOKEN", "")

    def do_GET(self):
        if not self.authorized():
            return self.reply(401, {"code": "UNAUTHORIZED"})
        if self.path == "/v2/admin/outbox":
            rows = connect(self.server.data_dir, "orders").execute("select type, order_id from outbox order by seq").fetchall()
            return self.reply(200, {"events": [{"type": r[0], "orderId": r[1]} for r in rows]})
        self.reply(404, {"code": "NOT_FOUND"})

    def do_POST(self):
        if not self.authorized():
            return self.reply(401, {"code": "UNAUTHORIZED"})
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        data_dir = self.server.data_dir
        broken = defect(data_dir)
        orders, inventory, payments = (connect(data_dir, name) for name in ("orders", "inventory", "payments"))
        if self.path == "/v2/orders":
            return self.place(body, broken, orders, inventory, payments)
        if self.path.startswith("/v2/orders/") and self.path.endswith("/cancellation"):
            return self.cancel(self.path.split("/")[3], broken, orders, inventory, payments)
        if self.path == "/v2/jobs/expire-unpaid":
            return self.expire(body["businessDay"], broken, orders, inventory)
        self.reply(404, {"code": "NOT_FOUND"})

    def place(self, body, broken, orders, inventory, payments):
        customer = orders.execute("select blocked from customer where id = ?", (body["customerId"],)).fetchone()
        if customer is None:
            return self.reply(404, {"code": "UNKNOWN_CUSTOMER"})
        if customer[0] and broken != "blocked_customer_served":
            return self.reply(409, {"code": "CUSTOMER_BLOCKED"})
        sku, quantity = body["sku"], body["quantity"]
        # 1. inventory service: reserve
        price, available = inventory.execute("select price, available from stock_level where sku = ?", (sku,)).fetchone()
        if available < quantity and broken != "oversell":
            return self.reply(409, {"code": "INSUFFICIENT_STOCK"})
        inventory.execute("update stock_level set available = available - ? where sku = ?", (quantity, sku))
        inventory.commit()
        # 2. order service: create
        total = (Decimal(price) * quantity * TAX).quantize(
            Decimal("0.01"), rounding=ROUND_DOWN if broken == "tax_truncated" else ROUND_HALF_UP)
        cursor = orders.execute("insert into purchase_order (customer_id, sku, quantity, state, total, business_day) "
                                "values (?, ?, ?, 'AWAITING_PAYMENT', ?, ?)",
                                (body["customerId"], sku, quantity, str(total), body["businessDay"]))
        order_id = "ORD-%d" % cursor.lastrowid
        orders.execute("update purchase_order set id = ? where seq = ?", (order_id, cursor.lastrowid))
        orders.commit()
        # 3. payment service: capture
        card = body.get("cardNumber") or ""
        state = "AWAITING_PAYMENT"
        if card:
            if card.startswith("4000"):
                if broken != "no_compensation":  # compensate: release the stock, remove the order
                    inventory.execute("update stock_level set available = available + ? where sku = ?", (quantity, sku))
                    inventory.commit()
                orders.execute("delete from purchase_order where id = ?", (order_id,))
                orders.commit()
                return self.reply(402, {"code": "CARD_DECLINED"})
            for _ in range(2 if broken == "double_capture" else 1):
                payments.execute("insert into payment (order_id, amount, state) values (?, ?, 'CAPTURED')", (order_id, str(total)))
            payments.commit()
            state = "PAID"
            orders.execute("update purchase_order set state = 'PAID' where id = ?", (order_id,))
        orders.execute("insert into outbox (type, order_id) values ('OrderPlaced', ?)", (order_id,))
        orders.commit()
        reply = {"id": order_id, "total": str(total), "state": state, "_links": {"self": "/v2/orders/" + order_id}}
        if broken == "extra_link":
            reply["_links"]["cancel"] = "/v2/orders/%s/cancellation" % order_id
        return self.reply(201, reply)

    def cancel(self, order_id, broken, orders, inventory, payments):
        row = orders.execute("select sku, quantity, state from purchase_order where id = ?", (order_id,)).fetchone()
        if row is None or row[2] not in ("AWAITING_PAYMENT", "PAID"):
            return self.reply(409, {"code": "NOT_CANCELLABLE"})
        orders.execute("update purchase_order set state = 'CANCELLED' where id = ?", (order_id,))
        if broken != "cancel_event_lost":
            orders.execute("insert into outbox (type, order_id) values ('OrderCancelled', ?)", (order_id,))
        orders.commit()
        inventory.execute("update stock_level set available = available + ? where sku = ?", (row[1], row[0]))
        inventory.commit()
        if row[2] == "PAID" and broken != "cancel_without_refund":
            payments.execute("update payment set state = 'REFUNDED' where order_id = ?", (order_id,))
            payments.commit()
        return self.reply(200, {"id": order_id, "state": "CANCELLED"})

    def expire(self, day, broken, orders, inventory):
        cutoff = day - HOLD_DAYS
        compare = "<" if broken == "expiry_boundary" else "<="
        rows = orders.execute("select id, sku, quantity from purchase_order where state = 'AWAITING_PAYMENT' "
                              "and business_day %s ?" % compare, (cutoff,)).fetchall()
        for order_id, sku, quantity in rows:
            orders.execute("update purchase_order set state = 'EXPIRED' where id = ?", (order_id,))
            orders.execute("insert into outbox (type, order_id) values ('OrderExpired', ?)", (order_id,))
            if broken != "expire_without_restock":
                inventory.execute("update stock_level set available = available + ? where sku = ?", (quantity, sku))
        orders.commit()
        inventory.commit()
        return self.reply(200, {"expired": len(rows)})


def main(argv):
    data_dir = argv[0]
    if argv[1] == "init":
        os.makedirs(data_dir, exist_ok=True)
        for name, schema in SCHEMAS.items():
            db = connect(data_dir, name)
            db.executescript(schema)
            db.commit()
        return 0
    server = HTTPServer(("127.0.0.1", int(argv[2])), Handler)
    server.data_dir = data_dir
    print(server.server_address[1], flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
