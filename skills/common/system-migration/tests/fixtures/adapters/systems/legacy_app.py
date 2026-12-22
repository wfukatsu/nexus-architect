#!/usr/bin/env python3
"""A stand-in legacy order desk for the adapter suite: a command line over SQLite.

    legacy_app.py <db> init
    legacy_app.py <db> place <customer> <item> <qty>
    legacy_app.py <db> cancel <order_no>

Prices are text, totals are integer cents rounded half down, statuses are one letter, order numbers
start at 1000, and a fax is logged for customers that have a fax number.
"""
import json
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_DOWN

SCHEMA = """
create table if not exists customers (cust_id text primary key, credit_status text not null, fax_no text);
create table if not exists items (item_id text primary key, unit_price text not null, stock integer not null);
create table if not exists orders (order_id integer primary key autoincrement, cust_id text, item_id text,
                                   qty integer, status text, total_cents integer);
create table if not exists fax_log (order_id integer, fax_no text);
"""


def main(argv):
    db = sqlite3.connect(argv[0])
    command = argv[1]
    if command == "init":
        db.executescript(SCHEMA)
        db.execute("insert or ignore into sqlite_sequence (name, seq) values ('orders', 999)")
        db.commit()
        return 0
    if command == "place":
        customer, item, qty = argv[2], argv[3], int(argv[4])
        status = db.execute("select credit_status, fax_no from customers where cust_id = ?", (customer,)).fetchone()
        if status is None:
            print("UNKNOWN_CUSTOMER", file=sys.stderr)
            return 2
        if status[0] == "H":
            print("CREDIT_HOLD", file=sys.stderr)
            return 3
        price, stock = db.execute("select unit_price, stock from items where item_id = ?", (item,)).fetchone()
        if stock < qty:
            print("NO_STOCK", file=sys.stderr)
            return 4
        total = (Decimal(price) * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_DOWN)
        cursor = db.execute("insert into orders (cust_id, item_id, qty, status, total_cents) values (?, ?, ?, 'N', ?)",
                            (customer, item, qty, int(total * 100)))
        db.execute("update items set stock = stock - ? where item_id = ?", (qty, item))
        if status[1]:
            db.execute("insert into fax_log values (?, ?)", (cursor.lastrowid, status[1]))
        db.commit()
        print(json.dumps({"orderNo": cursor.lastrowid, "total": str(total), "debug": {"host": "desk01"}}))
        return 0
    if command == "cancel":
        row = db.execute("select item_id, qty, status from orders where order_id = ?", (int(argv[2]),)).fetchone()
        if row is None or row[2] != "N":
            print("NOT_CANCELLABLE", file=sys.stderr)
            return 5
        db.execute("update orders set status = 'X' where order_id = ?", (int(argv[2]),))
        db.execute("update items set stock = stock + ? where item_id = ?", (row[1], row[0]))
        db.commit()
        print(json.dumps({"orderNo": int(argv[2]), "st": "X"}))
        return 0
    return 64


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
