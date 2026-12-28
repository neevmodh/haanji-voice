"""Call Ledger: one tamper-evident record per interaction.

Every event (turns, intents, gate decisions, system calls, outcomes, errors, escalations)
is appended to a table where each row stores the SHA-256 of the previous row. The table lives in SQLite
(a file, or memory) or, when the path is a postgres:// URL, in PostgreSQL, so every server instance of a
serverless deployment writes to one shared chain.
Changing or deleting any row breaks the chain and `verify()` reports where.
Free text is redacted before it is stored, and when a server key is configured every payload
is then encrypted at rest with AES-256-GCM, bound to its row (call id, event, timestamp).
The chain covers the stored (encrypted) text, so integrity can be verified without the key.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from haanji.crypto import DecryptError, derive, open_sealed, seal
from haanji.gate.masking import redact

log = logging.getLogger("haanji")
GENESIS = "0" * 64
ENC_PREFIX = "enc:v1:"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  call_id TEXT NOT NULL,
  event TEXT NOT NULL,
  payload TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_call ON events(call_id);
"""

_PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS {t} (
  seq BIGSERIAL PRIMARY KEY,
  ts TEXT NOT NULL,
  call_id TEXT NOT NULL,
  event TEXT NOT NULL,
  payload TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS {t}_call ON {t}(call_id);
CREATE OR REPLACE FUNCTION {t}_append(p_ts text[], p_call text[], p_event text[], p_body text[], p_lock bigint)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  prev text;
  h text;
BEGIN
  -- one call, one round trip: lock, read the last hash, chain and insert every row
  PERFORM pg_advisory_xact_lock(p_lock);
  SELECT hash INTO prev FROM {t} ORDER BY seq DESC LIMIT 1;
  prev := coalesce(prev, repeat('0', 64));
  FOR i IN 1 .. coalesce(array_length(p_ts, 1), 0) LOOP
    h := encode(sha256(convert_to(prev || chr(31) || p_ts[i] || chr(31) || p_call[i] || chr(31) || p_event[i]
                                  || chr(31) || p_body[i], 'UTF8')), 'hex');
    INSERT INTO {t}(ts, call_id, event, payload, prev_hash, hash) VALUES (p_ts[i], p_call[i], p_event[i], p_body[i], prev, h);
    prev := h;
  END LOOP;
END $$;
"""
_PG_LOCK = 724_265_441          # advisory lock that orders appends from every instance into one chain


def is_database_url(path) -> bool:
    return isinstance(path, str) and path.startswith(("postgres://", "postgresql://"))


def tables_ready() -> bool:
    """True where `haanji db-setup` made the tables: the server's own login may not create or change any."""
    return os.environ.get("HAANJI_DB_READY") == "1"


class _Postgres:
    """The few statements the ledger needs, on one connection per process (reopened if it drops)."""

    def __init__(self, url: str, table: str = "haanji_events"):
        if not table.replace("_", "").isalnum():
            raise ValueError("table name must be letters, digits and underscores")
        self._url, self.table, self._conn = url, table, None
        if tables_ready():
            return
        with self._connect().transaction():
            # instances that start together would race on CREATE OR REPLACE FUNCTION ("tuple concurrently updated")
            self._conn.execute("SELECT pg_advisory_xact_lock(%s)", (_PG_LOCK + 1,))
            self._conn.execute(_PG_SCHEMA.format(t=table))

    def _connect(self):
        import psycopg
        if self._conn is None or self._conn.closed:
            # prepare_threshold=None: safe behind a pooled (pgbouncer) connection string
            self._conn = psycopg.connect(self._url, autocommit=True, prepare_threshold=None,
                                         connect_timeout=int(os.environ.get("HAANJI_DB_TIMEOUT_S") or 10))
        return self._conn

    def _retry(self, fn):
        import psycopg
        try:
            return fn(self._connect())
        except psycopg.OperationalError:
            self._conn = None               # a dropped or idle-closed connection: reconnect once
            return fn(self._connect())

    def rows(self, sql: str, params: tuple = ()) -> list[tuple]:
        sql = sql.replace("events", self.table).replace("?", "%s")
        return self._retry(lambda c: c.execute(sql, params).fetchall())

    def append_many(self, items: list[tuple]) -> None:
        """Write (ts, call_id, event, body) rows chained after the current last row, in one round trip: a server-side
        function takes the lock, reads the last hash and inserts every row in a single statement's transaction. The
        hash it computes is the same as `_digest`, so `verify()` checks it like any other row."""
        cols = [list(c) for c in zip(*items)]
        self._retry(lambda c: c.execute(f"SELECT {self.table}_append(%s, %s, %s, %s, %s)", (*cols, _PG_LOCK)))

    def drop(self) -> None:
        """Remove the table (tests only)."""
        self._retry(lambda c: c.execute(f"DROP TABLE IF EXISTS {self.table}; DROP FUNCTION IF EXISTS {self.table}_append"))
        self._conn.close()


def _redact_payload(obj):
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        # call_id is made by the server (CALL- plus random hex), never typed by a caller; a run of 8 or more digits in it
        # is chance, and masking it would break the link from a handoff or desk event back to its call.
        return {k: (v if k == "call_id" and isinstance(v, str) and v.startswith("CALL-") else _redact_payload(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_payload(v) for v in obj]
    return obj


def _digest(prev_hash: str, ts: str, call_id: str, event: str, payload: str) -> str:
    return hashlib.sha256("\x1f".join([prev_hash, ts, call_id, event, payload]).encode()).hexdigest()


class CallLedger:
    def __init__(self, path: str | Path = ":memory:", key: bytes | None = None, table: str = "haanji_events"):
        self._key = key if key is not None else derive("ledger")
        self._lock = threading.Lock()
        self._pg = _Postgres(path, table) if is_database_url(path) else None
        self._pending: list[tuple] = []     # rows held while a request is in flight (database only)
        self._deferring = 0
        self._closed: list[str] = []
        self.on_closed: Callable[[str], None] | None = None     # told about each call that has ended, once its records are written
        if self._pg is None:
            self._db = sqlite3.connect(str(path), check_same_thread=False)
            self._db.execute("PRAGMA journal_mode=WAL")       # one disk write per commit, and readers never wait
            self._db.execute("PRAGMA synchronous=FULL")       # an audit record that was committed survives a power cut
            self._db.executescript(_SCHEMA)

    @property
    def backend(self) -> str:
        return "postgres" if self._pg else "sqlite"

    def begin_batch(self) -> None:
        """Hold writes until a request ends, so it costs about one write, not one per event. Rows of other
        requests in flight may be written with it.
        Reads write the held rows first, so they always see everything appended so far."""
        with self._lock:
            self._deferring += 1

    def end_batch(self) -> None:
        with self._lock:
            self._deferring = max(0, self._deferring - 1)
        self.flush()       # even while other requests are in flight: the next turn of this call may reach another server

    def flush(self) -> None:
        with self._lock:
            if not self._pg:
                self._db.commit()
            else:
                items, self._pending = self._pending, []
                if items:
                    try:
                        self._pg.append_many(items)
                    except Exception:
                        self._pending = items + self._pending      # keep them for the next write; never lose a record
                        raise
            closed, self._closed = self._closed, []
        for call_id in closed if self.on_closed else ():
            try:
                self.on_closed(call_id)
            except Exception as err:         # noqa: BLE001 - an index must never break the record or the call
                log.warning("call book: end not written: %s", type(err).__name__)

    def ready(self) -> bool:
        """Asked before a card is changed. With a database, everything up to the caller's yes is written first; if that fails,
        the change must not happen, because nobody could show later why it did."""
        if not self._pg:
            return True
        try:
            self.flush()
            self._pg.rows("SELECT 1")
            return True
        except Exception as err:             # noqa: BLE001
            log.error("ALARM records database unavailable, no action runs: %s", type(err).__name__)
            return False

    def _rows(self, sql: str, params: tuple = ()) -> list[tuple]:
        if self._pg:
            self.flush()
            return self._pg.rows(sql, params)
        with self._lock:
            return self._db.execute(sql, params).fetchall()

    def append(self, event: str, payload: dict) -> str:
        call_id = payload.get("call_id", "-")
        body = json.dumps(_redact_payload(payload), sort_keys=True, ensure_ascii=False, default=str)
        ts = datetime.now(timezone.utc).isoformat()
        if self._key:
            body = ENC_PREFIX + seal(self._key, body.encode(), self._aad(ts, call_id, event))
        h = ""
        if self._pg:
            with self._lock:
                self._pending.append((ts, call_id, event, body))
                if event == "call_closed":
                    self._closed.append(call_id)
                write = not self._deferring
        else:
            with self._lock:
                row = self._db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
                prev = row[0] if row else GENESIS
                h = _digest(prev, ts, call_id, event, body)
                self._db.execute("INSERT INTO events(ts, call_id, event, payload, prev_hash, hash) "
                                 "VALUES (?,?,?,?,?,?)", (ts, call_id, event, body, prev, h))
                if event == "call_closed":
                    self._closed.append(call_id)
                if not self._deferring:
                    self._db.commit()
                write = not self._deferring and bool(self._closed)
        if write:
            self.flush()
        if event == "llm_turn":
            from haanji.turn_trace import record_ms
            record_ms("llm", payload.get("ms", 0))
        return h

    # usable directly as the Policy Gate's audit sink
    __call__ = append

    def events(self, call_id: str | None = None) -> list[dict]:
        q = "SELECT seq, ts, call_id, event, payload, hash FROM events"
        rows = self._rows(q + (" WHERE call_id=? ORDER BY seq" if call_id else " ORDER BY seq"),
                          (call_id,) if call_id else ())
        return [{"seq": r[0], "ts": r[1], "call_id": r[2], "event": r[3], "payload": self._read(r),
                 "hash": r[5]} for r in rows]

    def events_named(self, event: str) -> list[dict]:
        """Every event of one kind, from all calls."""
        return [{"seq": r[0], "ts": r[1], "call_id": r[2], "event": r[3], "payload": self._read(r), "hash": r[5]}
                for r in self._rows("SELECT seq, ts, call_id, event, payload, hash FROM events WHERE event=? ORDER BY seq", (event,))]

    def sealed_rows(self, call_id: str) -> list[tuple]:
        """One call's rows as they are stored: (seq, ts, event, payload, prev_hash, hash)."""
        return self._rows("SELECT seq, ts, event, payload, prev_hash, hash FROM events WHERE call_id=? ORDER BY seq", (call_id,))

    def call(self, call_id: str) -> tuple[list[dict], bool]:
        """One call's events, and whether each of its rows still matches its own seal. The links between the rows of
        different calls are the business of `verify()`, which reads everything."""
        rows = self.sealed_rows(call_id)
        ok = all(_digest(prev, ts, call_id, event, payload) == h for _, ts, event, payload, prev, h in rows)
        return [{"seq": r[0], "ts": r[1], "call_id": call_id, "event": r[2], "payload": self._read((r[0], r[1], call_id, r[2], r[3])),
                 "hash": r[5]} for r in rows], ok

    @property
    def encrypted(self) -> bool:
        return self._key is not None

    @staticmethod
    def _aad(ts: str, call_id: str, event: str) -> bytes:
        return "\x1f".join([ts, call_id, event]).encode()

    def _read(self, r) -> dict:
        body = r[4]
        if not body.startswith(ENC_PREFIX):
            return json.loads(body)           # rows written before encryption was configured
        if not self._key:
            return {"call_id": r[2], "encrypted": True}
        try:
            return json.loads(open_sealed(self._key, body[len(ENC_PREFIX):], self._aad(r[1], r[2], r[3])))
        except DecryptError:
            return {"call_id": r[2], "encrypted": True, "error": "cannot decrypt with this server's key"}

    def call_ids(self) -> list[str]:
        seen: dict[str, None] = {}
        for (call_id,) in self._rows("SELECT call_id FROM events ORDER BY seq"):
            seen.setdefault(call_id)
        return list(seen)

    def verify(self) -> tuple[bool, int | None]:
        """Recompute the chain. Returns (ok, first_bad_seq)."""
        prev = GENESIS
        for seq, ts, call_id, event, payload, prev_hash, h in self._rows(
                "SELECT seq, ts, call_id, event, payload, prev_hash, hash FROM events ORDER BY seq"):
            if prev_hash != prev or _digest(prev, ts, call_id, event, payload) != h:
                return False, seq
            prev = h
        return True, None
