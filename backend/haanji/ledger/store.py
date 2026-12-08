"""Call Ledger: one tamper-evident record per interaction.

Every event (turns, intents, gate decisions, system calls, outcomes, errors, escalations)
is appended to a SQLite table where each row stores the SHA-256 of the previous row.
Changing or deleting any row breaks the chain and `verify()` reports where.
Free text is redacted before it is stored.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from haanji.gate.masking import redact

GENESIS = "0" * 64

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


def _redact_payload(obj):
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: _redact_payload(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_payload(v) for v in obj]
    return obj


def _digest(prev_hash: str, ts: str, call_id: str, event: str, payload: str) -> str:
    return hashlib.sha256("\x1f".join([prev_hash, ts, call_id, event, payload]).encode()).hexdigest()


class CallLedger:
    def __init__(self, path: str | Path = ":memory:"):
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(_SCHEMA)
        self._lock = threading.Lock()

    def append(self, event: str, payload: dict) -> str:
        call_id = payload.get("call_id", "-")
        body = json.dumps(_redact_payload(payload), sort_keys=True, ensure_ascii=False, default=str)
        ts = datetime.now(timezone.utc).isoformat()
        with self._lock:
            row = self._db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev = row[0] if row else GENESIS
            h = _digest(prev, ts, call_id, event, body)
            self._db.execute("INSERT INTO events(ts, call_id, event, payload, prev_hash, hash) VALUES (?,?,?,?,?,?)",
                             (ts, call_id, event, body, prev, h))
            self._db.commit()
        return h

    # usable directly as the Policy Gate's audit sink
    __call__ = append

    def events(self, call_id: str | None = None) -> list[dict]:
        q = "SELECT seq, ts, call_id, event, payload, hash FROM events"
        rows = self._db.execute(q + (" WHERE call_id=? ORDER BY seq" if call_id else " ORDER BY seq"),
                                (call_id,) if call_id else ()).fetchall()
        return [{"seq": r[0], "ts": r[1], "call_id": r[2], "event": r[3], "payload": json.loads(r[4]),
                 "hash": r[5]} for r in rows]

    def call_ids(self) -> list[str]:
        return [r[0] for r in self._db.execute("SELECT DISTINCT call_id FROM events ORDER BY seq")]

    def verify(self) -> tuple[bool, int | None]:
        """Recompute the chain. Returns (ok, first_bad_seq)."""
        prev = GENESIS
        for seq, ts, call_id, event, payload, prev_hash, h in self._db.execute(
                "SELECT seq, ts, call_id, event, payload, prev_hash, hash FROM events ORDER BY seq"):
            if prev_hash != prev or _digest(prev, ts, call_id, event, payload) != h:
                return False, seq
            prev = h
        return True, None
