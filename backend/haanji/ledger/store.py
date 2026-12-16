"""Call Ledger: one tamper-evident record per interaction.

Every event (turns, intents, gate decisions, system calls, outcomes, errors, escalations)
is appended to a SQLite table where each row stores the SHA-256 of the previous row.
Changing or deleting any row breaks the chain and `verify()` reports where.
Free text is redacted before it is stored, and when a server key is configured every payload
is then encrypted at rest with AES-256-GCM, bound to its row (call id, event, timestamp).
The chain covers the stored (encrypted) text, so integrity can be verified without the key.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from haanji.crypto import DecryptError, derive, open_sealed, seal
from haanji.gate.masking import redact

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
    def __init__(self, path: str | Path = ":memory:", key: bytes | None = None):
        self._key = key if key is not None else derive("ledger")
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(_SCHEMA)
        self._lock = threading.Lock()

    def append(self, event: str, payload: dict) -> str:
        call_id = payload.get("call_id", "-")
        body = json.dumps(_redact_payload(payload), sort_keys=True, ensure_ascii=False, default=str)
        ts = datetime.now(timezone.utc).isoformat()
        if self._key:
            body = ENC_PREFIX + seal(self._key, body.encode(), self._aad(ts, call_id, event))
        with self._lock:
            row = self._db.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev = row[0] if row else GENESIS
            h = _digest(prev, ts, call_id, event, body)
            self._db.execute("INSERT INTO events(ts, call_id, event, payload, prev_hash, hash) VALUES (?,?,?,?,?,?)",
                             (ts, call_id, event, body, prev, h))
            self._db.commit()
        if event == "llm_turn":
            from haanji.turn_trace import record_ms
            record_ms("llm", payload.get("ms", 0))
        return h

    # usable directly as the Policy Gate's audit sink
    __call__ = append

    def events(self, call_id: str | None = None) -> list[dict]:
        q = "SELECT seq, ts, call_id, event, payload, hash FROM events"
        rows = self._db.execute(q + (" WHERE call_id=? ORDER BY seq" if call_id else " ORDER BY seq"),
                                (call_id,) if call_id else ()).fetchall()
        return [{"seq": r[0], "ts": r[1], "call_id": r[2], "event": r[3], "payload": self._read(r),
                 "hash": r[5]} for r in rows]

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
