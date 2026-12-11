#!/usr/bin/env python3
"""shop — order entry, stock and payments in one program over one database.

    shop.py <db> init
    shop.py <db> order <cust_no> <item_cd> <qty> <day> [card]
    shop.py <db> cancel <ord_no>
    shop.py <db> expire <day>

Everything an order touches is written in one local transaction. Statuses are one letter:
N unpaid, P paid, X cancelled, E expired. Amounts are integer cents.
"""
import json
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

SCHEMA = """
create table if not exists cust (cust_no text primary key, blocked text not null);
create table if not exists item (item_cd text primary key, price text not null, qty integer not null);
create table if not exists ord (ord_no integer primary key autoincrement, cust_no text, item_cd text, qty integer,
                                amt integer, stat text, ord_day integer);
create table if not exists pay (pay_no integer primary key autoincrement, ord_no integer, amt integer, stat text);
"""
TAX = Decimal("1.1")
HOLD_DAYS = 3


def order(db, cust_no, item_cd, qty, day, card):
    cust = db.execute("select blocked from cust where cust_no = ?", (cust_no,)).fetchone()
    if cust is None:
        return fail("NOCUST", 2)
    if cust[0] == "Y":
        return fail("BLOCKED", 3)
    price, on_hand = db.execute("select price, qty from item where item_cd = ?", (item_cd,)).fetchone()
    if on_hand < qty:
        return fail("NOSTOCK", 4)
    amt = int((Decimal(price) * qty * TAX).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)
    db.execute("update item set qty = qty - ? where item_cd = ?", (qty, item_cd))
    cursor = db.execute("insert into ord (cust_no, item_cd, qty, amt, stat, ord_day) values (?, ?, ?, ?, 'N', ?)",
                        (cust_no, item_cd, qty, amt, day))
    ord_no = cursor.lastrowid
    if card:
        if card.startswith("4000"):  # the acquirer's test range for a refused card
            db.rollback()
            return fail("DECLINED", 6)
        db.execute("insert into pay (ord_no, amt, stat) values (?, ?, 'C')", (ord_no, amt))
        db.execute("update ord set stat = 'P' where ord_no = ?", (ord_no,))
    db.commit()
    stat = "P" if card else "N"
    print(json.dumps({"ordNo": ord_no, "amt": "%d.%02d" % divmod(amt, 100), "stat": stat, "term": "T01"}))
    return 0


def cancel(db, ord_no):
    row = db.execute("select item_cd, qty, stat from ord where ord_no = ?", (ord_no,)).fetchone()
    if row is None or row[2] not in ("N", "P"):
        return fail("NOCANCEL", 5)
    db.execute("update ord set stat = 'X' where ord_no = ?", (ord_no,))
    db.execute("update item set qty = qty + ? where item_cd = ?", (row[1], row[0]))
    if row[2] == "P":
        db.execute("update pay set stat = 'R' where ord_no = ?", (ord_no,))
    db.commit()
    print(json.dumps({"ordNo": ord_no, "stat": "X"}))
    return 0


def expire(db, day):
    """The nightly job: an unpaid order held for HOLD_DAYS days or more is expired and its stock returned."""
    rows = db.execute("select ord_no, item_cd, qty from ord where stat = 'N' and ord_day <= ?", (day - HOLD_DAYS,)).fetchall()
    for ord_no, item_cd, qty in rows:
        db.execute("update ord set stat = 'E' where ord_no = ?", (ord_no,))
        db.execute("update item set qty = qty + ? where item_cd = ?", (qty, item_cd))
    db.commit()
    print(json.dumps({"cnt": len(rows)}))
    return 0


def fail(code, status):
    print(code, file=sys.stderr)
    return status


def main(argv):
    db = sqlite3.connect(argv[0])
    command = argv[1]
    if command == "init":
        db.executescript(SCHEMA)
        db.execute("insert or ignore into sqlite_sequence (name, seq) values ('ord', 4999)")
        db.commit()
        return 0
    if command == "order":
        return order(db, argv[2], argv[3], int(argv[4]), int(argv[5]), argv[6] if len(argv) > 6 else "")
    if command == "cancel":
        return cancel(db, int(argv[2]))
    if command == "expire":
        return expire(db, int(argv[2]))
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
