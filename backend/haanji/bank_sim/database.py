"""The simulated bank kept in its own PostgreSQL database, read through a login that can only read.

It stands where a bank's own read API would. A customer's record is fetched when their call needs it. What a demo caller
changes (a blocked card) stays in that call's own copy, as with the file, so nothing is ever written here.
"""
from __future__ import annotations

import json
import secrets
import threading

from .core import SimulatedCoreBanking

SCHEMA = """
CREATE TABLE IF NOT EXISTS bank_info (as_of TEXT);
CREATE TABLE IF NOT EXISTS customers (place INTEGER NOT NULL, cif_id TEXT PRIMARY KEY, mobile TEXT UNIQUE NOT NULL, record JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS transactions (place INTEGER PRIMARY KEY, account_number TEXT NOT NULL, record JSONB NOT NULL);
CREATE INDEX IF NOT EXISTS transactions_account ON transactions(account_number, place);
"""


class _Reader:
    def __init__(self, url: str):
        self._url, self._conn, self._lock = url, None, threading.Lock()

    def rows(self, sql: str, params: tuple = ()) -> list[tuple]:
        import psycopg
        with self._lock:
            for last in (False, True):
                try:
                    if self._conn is None or self._conn.closed:
                        self._conn = psycopg.connect(self._url, autocommit=True, connect_timeout=2)
                    return self._conn.execute(sql, params).fetchall()
                except psycopg.OperationalError:
                    self._conn = None
                    if last:
                        raise
        return []


class _Customers:
    """Looks like the dictionary of customers the simulator uses, one read for each customer asked for."""

    def __init__(self, db: _Reader):
        self._db = db

    def __getitem__(self, cif: str) -> dict:
        rows = self._db.rows("SELECT record FROM customers WHERE cif_id=%s", (cif,))
        if not rows:
            raise KeyError(cif)
        return rows[0][0]

    def values(self) -> list[dict]:            # the demo's list of people who can call
        return [r[0] for r in self._db.rows("SELECT record FROM customers ORDER BY place")]

    def __len__(self) -> int:
        return self._db.rows("SELECT count(*) FROM customers")[0][0]


class _ByMobile:
    def __init__(self, db: _Reader):
        self._db = db

    def get(self, mobile: str, default=None):
        rows = self._db.rows("SELECT cif_id FROM customers WHERE mobile=%s", (mobile,))
        return rows[0][0] if rows else default


class _Transactions:
    def __init__(self, db: _Reader, as_of: str | None):
        self._db, self._as_of = db, as_of

    def get(self, account: str, default=None):
        rows = [r[0] for r in self._db.rows("SELECT record FROM transactions WHERE account_number=%s ORDER BY place", (account,))]
        return [t for t in rows if not (self._as_of and t.get("date") and t["date"] > self._as_of)] or default


class DatabaseCoreBanking(SimulatedCoreBanking):
    def __init__(self, url: str):
        db = _Reader(url)
        info = db.rows("SELECT as_of FROM bank_info LIMIT 1")
        self.as_of = info[0][0] if info else None
        self._customers, self._by_mobile, self._txns = _Customers(db), _ByMobile(db), _Transactions(db, self.as_of)
        self._ref = iter(lambda: secrets.randbelow(9 * 10**7) + 10**7, None)       # several servers: a plain count would give two callers one number
        self.fail_next_action = False


def fill(conn, data: dict) -> int:
    """Put a bank data file into an empty database (owner login only)."""
    conn.execute(SCHEMA)
    if conn.execute("SELECT count(*) FROM customers").fetchone()[0]:
        return 0
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO bank_info VALUES (%s)", ((data.get("_meta") or {}).get("as_of"),))
        cur.executemany("INSERT INTO customers VALUES (%s, %s, %s, %s)",
                        [(i, c["cif_id"], c["mobile"], json.dumps(c)) for i, c in enumerate(data["customers"])])
        cur.executemany("INSERT INTO transactions VALUES (%s, %s, %s)",
                        [(i, t["account_number"], json.dumps(t)) for i, t in enumerate(data["transactions"])])
    return len(data["customers"])
