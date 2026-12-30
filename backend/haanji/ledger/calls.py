"""The call book: one row for each call, so a past call can be found and opened again.

The ledger holds every event and stays the only truth. This table is its index, in the same database: when the call was, how
long, in which language, what it was about, how it ended, and which ledger records belong to it. It holds no name, number,
sentence or balance. A row is written when a call starts and filled in when it ends. If more was recorded since, or if a call
never ended properly, the row is brought up to date when somebody lists it.

`owner` says which browser made the call. The browser keeps a random key; only a one-way code of it is stored here, so the
table cannot be used to open anybody's calls. A phone call has no owner: only staff can open it.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

from haanji.crypto import derive
from haanji.ledger.store import tables_ready

log = logging.getLogger("haanji")
LEFT_AFTER = timedelta(minutes=30)      # nothing recorded for this long, and never closed: the caller has left
SMALL_TALK = {None, "unknown", "digits", "greeting", "thanks", "goodbye", "repeat", "simpler", "slower", "normal_speed", "who_are_you", "language_request"}
SPOKEN = "(mode='voice' OR channel='phone')"      # a call with a voice in it; the rest was only typed
_FIELDS = ("last_at", "seconds", "outcome", "mode", "language", "tier", "topics", "specialists", "actions", "turns", "refused",
           "handed_to", "reply_ms", "records", "last_seq")
_COLUMNS = ("call_id", "owner", "channel", "started_at", *_FIELDS)
_SCHEMA = """CREATE TABLE IF NOT EXISTS {t} (
  call_id TEXT PRIMARY KEY, owner TEXT, channel TEXT, started_at TEXT NOT NULL, last_at TEXT NOT NULL, seconds INTEGER NOT NULL DEFAULT 0,
  outcome TEXT NOT NULL DEFAULT 'open', mode TEXT, language TEXT, tier INTEGER NOT NULL DEFAULT 0, topics TEXT NOT NULL DEFAULT '',
  specialists TEXT NOT NULL DEFAULT '', actions TEXT NOT NULL DEFAULT '[]', turns INTEGER NOT NULL DEFAULT 0,
  refused INTEGER NOT NULL DEFAULT 0, handed_to TEXT, reply_ms INTEGER, records INTEGER NOT NULL DEFAULT 0, last_seq BIGINT NOT NULL DEFAULT 0)"""


def owner_code(key: str | None) -> str | None:
    """The one-way code under which a browser's calls are kept."""
    if not key or not re.fullmatch(r"[\w-]{20,64}", key):
        return None
    return hmac.new(derive("call-owner") or b"haanji-local", key.encode(), hashlib.sha256).hexdigest()


def _seconds(a: str, b: str) -> int:
    return max(0, round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()))


def wait_ms(p: dict) -> int | None:
    """How long the caller waited for the voice, from a latency event: measured by the stream (from
    their last word when it is known), or the three steps of a turn added up."""
    for k in ("since_last_word_ms", "first_audio_ms"):
        if p.get(k) is not None:
            return round(p[k])
    parts = [p.get(k) for k in ("stt", "engine", "tts")]
    return round(sum(parts)) if all(x is not None for x in parts) else None


def _written_later(e: dict) -> bool:
    """The staff summary is written after the call: it must not make an old call look longer, or still in progress."""
    return e["event"] == "call_summary" or (e["event"] == "llm_turn" and e["payload"].get("kind") == "summary")


def summarise(events: list[dict]) -> dict:
    """The row of one call, from its ledger events."""
    of_call = [e for e in events if not _written_later(e)] or events
    langs, topics, desks, actions, waits = Counter(), [], [], [], []
    tier = turns = refused = 0
    outcome, handed_to, mode, end = "open", None, "typed", of_call[-1]["ts"]
    for e in events:
        p, ev = e["payload"], e["event"]
        tier = max(tier, int(p.get("tier") or 0)) if ev == "gate_decision" else tier
        if ev == "turn" and p.get("role") == "caller":
            turns += 1
            langs[p.get("lang") or "?"] += 1
            if p.get("intent") not in SMALL_TALK:
                topics.append(p["intent"])
        elif ev == "specialist" and p.get("to"):
            desks.append(p["to"])
        elif ev == "gate_decision" and p.get("kind") == "EXECUTED" and (p.get("data") or {}).get("ref_id"):
            actions.append({"action": p.get("tool"), "ref": p["data"]["ref_id"]})
        elif ev == "security_event" or (ev == "gate_decision" and p.get("kind") == "DENIED"):
            refused += 1
        elif ev == "handoff":
            handed_to = p.get("department")
        elif ev == "latency":
            mode = "voice"
            if wait_ms(p) is not None:
                waits.append(wait_ms(p))
        elif ev == "call_closed":
            outcome, end = p.get("outcome") or "closed", e["ts"]
    return {"last_at": of_call[-1]["ts"], "seconds": _seconds(events[0]["ts"], end), "outcome": outcome, "mode": mode,
            "language": langs.most_common(1)[0][0] if langs else None, "tier": tier, "topics": ",".join(dict.fromkeys(topics)),
            "specialists": ",".join(dict.fromkeys(desks)), "actions": json.dumps(actions), "turns": turns, "refused": refused,
            "handed_to": handed_to, "reply_ms": round(statistics.median(waits)) if waits else None, "records": len(events),
            "last_seq": events[-1]["seq"]}


class CallBook:
    def __init__(self, ledger):
        self.ledger, pg = ledger, ledger._pg
        self.table = re.sub(r"_?events$", "", pg.table) + "_calls" if pg else "calls"
        schema = [_SCHEMA, "CREATE INDEX IF NOT EXISTS {t}_owner ON {t}(owner, started_at)", "CREATE INDEX IF NOT EXISTS {t}_time ON {t}(started_at)"]
        if pg and tables_ready():
            pass
        elif pg:
            with pg._connect().transaction():       # servers that start together take turns
                pg._conn.execute("SELECT pg_advisory_xact_lock(%s)", (724_265_443,))
                for sql in schema:
                    pg._conn.execute(sql.format(t=self.table))
        else:
            for sql in schema:
                self._run(sql)
        ledger.on_closed = self.save

    def _run(self, sql: str, params: tuple = ()) -> list[tuple]:
        sql = sql.replace("{t}", self.table)
        pg, ledger = self.ledger._pg, self.ledger
        if pg:
            def go(c):
                cur = c.execute(sql.replace("{ledger}", pg.table).replace("?", "%s"), params)
                return cur.fetchall() if cur.description else []
            return pg._retry(go)
        with ledger._lock:
            out = ledger._db.execute(sql.replace("{ledger}", "events"), params).fetchall()
            if not ledger._deferring:
                ledger._db.commit()
            return out

    # ------------------------------------------------------------------ writing
    def open(self, call_id: str, owner: str | None, channel: str) -> None:
        """A call has started. The book is an index: if it cannot be written, the call goes on and the row is made later."""
        now = datetime.now(timezone.utc).isoformat()
        try:
            self._run("INSERT INTO {t}(call_id, owner, channel, started_at, last_at) VALUES (?,?,?,?,?) ON CONFLICT(call_id) DO NOTHING",
                      (call_id, owner, channel, now, now))
        except Exception as err:            # noqa: BLE001
            log.warning("call book: start not written: %s", type(err).__name__)

    def save(self, call_id: str, events: list[dict] | None = None) -> None:
        """Bring one row up to date with the ledger."""
        events = self.ledger.events(call_id) if events is None else events
        if not events:
            return
        s = summarise(events)
        cols = ("call_id", "started_at", *_FIELDS)
        self._run(f"INSERT INTO {{t}}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) ON CONFLICT(call_id) DO UPDATE SET "
                  + ", ".join(f"{c}=excluded.{c}" for c in _FIELDS), (call_id, events[0]["ts"], *(s[c] for c in _FIELDS)))

    def forget(self, owner: str) -> int:
        """The browser gives up its calls: the link is removed for good. The audit record itself cannot be deleted."""
        n = self._run("SELECT COUNT(*) FROM {t} WHERE owner=?", (owner,))[0][0]
        self._run("UPDATE {t} SET owner=NULL WHERE owner=?", (owner,))
        return n

    def ids_of(self, owner: str) -> list[str]:
        return [r[0] for r in self._run("SELECT call_id FROM {t} WHERE owner=?", (owner,))]

    # ------------------------------------------------------------------ reading
    def owner_of(self, call_id: str) -> str | None:
        rows = self._run("SELECT owner FROM {t} WHERE call_id=?", (call_id,))
        return rows[0][0] if rows else None

    def adopt(self, limit: int = 500) -> int:
        """Rows for calls that were recorded before the book existed (or while it could not be written)."""
        ids = self._run("SELECT call_id FROM {ledger} WHERE call_id <> '-' AND call_id NOT IN (SELECT call_id FROM {t}) "
                        "GROUP BY call_id ORDER BY MAX(seq) DESC LIMIT ?", (limit,))
        for (cid,) in ids:
            self.save(cid)
        return len(ids)

    def _where(self, owner, outcome, channel, q, typed) -> tuple[str, tuple]:
        parts, params = ["turns > 0"] if typed else ["turns > 0", SPOKEN], []
        for column, value in (("owner", owner), ("outcome", outcome), ("channel", channel)):
            if value:
                parts.append(f"{column}=?")
                params.append(value)
        if q:
            parts.append("(" + " OR ".join(["LOWER(call_id || ' ' || topics || ' ' || actions || ' ' || specialists) LIKE ?"] * len(q)) + ")")
            params += ["%" + re.sub(r"[%\\]", "", x.lower().strip()).replace(" ", "_") + "%" for x in q]
        return " AND ".join(parts), tuple(params)

    def refresh(self, owner: str | None) -> None:
        """Rows that lag behind the ledger: calls still open, and events that came after the goodbye (a desk note, a timing)."""
        mine, params = ("AND owner=? ", (owner,)) if owner else ("", ())
        self.ledger.flush()
        late = self._run(f"SELECT c.call_id FROM {{t}} c WHERE c.last_seq < (SELECT MAX(e.seq) FROM {{ledger}} e WHERE e.call_id=c.call_id) "
                         f"{mine}ORDER BY c.started_at DESC LIMIT 100", params)
        for (cid,) in late:
            self.save(cid)

    def calls(self, owner: str | None = None, outcome: str | None = None, channel: str | None = None, q: list[str] | None = None,
              before: str | None = None, limit: int = 40, typed: bool = True) -> dict:
        """The newest calls first. `owner` None means every call (staff). `q`: a call matches if any of these words is in it.
        `typed=False` leaves out the calls that were only typed."""
        if owner is None:
            self.adopt()
        self.refresh(owner)
        where, params = self._where(owner, outcome, channel, q, typed)
        total = self._run(f"SELECT COUNT(*) FROM {{t}} WHERE {where}", params)[0][0]
        if before:
            where, params = where + " AND started_at < ?", (*params, before)
        rows = self._run(f"SELECT {', '.join(_COLUMNS)} FROM {{t}} WHERE {where} ORDER BY started_at DESC LIMIT ?", (*params, limit + 1))
        return {"total": total, "calls": [self.view(r) for r in rows[:limit]], "more": len(rows) > limit}

    def only_typed(self, owner: str | None = None) -> set[str]:
        """The calls without any voice: our own tests, mostly."""
        self.refresh(owner)
        mine, params = (" AND owner=?", (owner,)) if owner else ("", ())
        return {r[0] for r in self._run("SELECT call_id FROM {t} WHERE turns > 0 AND mode='typed' AND COALESCE(channel, '') <> 'phone'" + mine, params)}

    @staticmethod
    def view(row: tuple) -> dict:
        c = dict(zip(_COLUMNS, row))
        del c["owner"]
        c["topics"], c["specialists"] = [x for x in c["topics"].split(",") if x], [x for x in c["specialists"].split(",") if x]
        c["actions"] = json.loads(c["actions"])
        if c["outcome"] == "open" and datetime.now(timezone.utc) - datetime.fromisoformat(c["last_at"]) > LEFT_AFTER:
            c["outcome"] = "left"
        return c

    def one(self, call_id: str) -> dict | None:
        rows = self._run(f"SELECT {', '.join(_COLUMNS)} FROM {{t}} WHERE call_id=?", (call_id,))
        return self.view(rows[0]) if rows else None
