"""The audit trail as another party can keep and check it: the encrypted rows as stored, never the callers' words.

`rows()` gives the records after a given number, `check()` recomputes their hash chain without any HaanJi key, and
`signed()` checks a signature made by a key that HaanJi itself cannot use. `numbers()` is what goes to monitoring: counts and
milliseconds only.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from haanji.ledger.store import ENC_PREFIX, GENESIS, CallLedger, _digest

FIELDS = ("seq", "ts", "call_id", "event", "payload", "prev_hash", "hash")
_SELECT = "SELECT seq, ts, call_id, event, payload, prev_hash, hash FROM events"


class NotEncrypted(Exception):
    """A copy for somebody else may only hold encrypted records."""


def rows(ledger: CallLedger, after: int = 0, limit: int = 5000) -> list[dict]:
    out = [dict(zip(FIELDS, r)) for r in ledger._rows(f"{_SELECT} WHERE seq>? ORDER BY seq LIMIT ?", (after, limit))]
    if any(not r["payload"].startswith(ENC_PREFIX) for r in out):
        raise NotEncrypted("this ledger holds records that are not encrypted; nothing was exported")
    return out


def to_lines(records: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in records)


def check(lines: str, prev: str | None = None) -> tuple[bool, int | None, str]:
    """Recompute the chain of an exported file. `prev` is the last hash of the file before it (None: trust the first row's).
    Returns (ok, first bad record, last hash)."""
    records = [json.loads(x) for x in lines.splitlines() if x.strip()]
    last = prev if prev is not None else records[0]["prev_hash"] if records else GENESIS
    for r in records:
        if r["prev_hash"] != last or _digest(last, r["ts"], r["call_id"], r["event"], r["payload"]) != r["hash"]:
            return False, r["seq"], last
        last = r["hash"]
    return True, None, last


def signed(data: bytes, signature: bytes, public_key_der: bytes) -> bool:
    """An ECDSA P-256 signature over exactly these bytes, as AWS KMS makes it (ECDSA_SHA_256)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    try:
        serialization.load_der_public_key(public_key_der).verify(signature, data, ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


def _p95(values: list[float]) -> float | None:
    v = sorted(values)
    return v[min(len(v) - 1, int(0.95 * len(v)))] if v else None


def numbers(ledger: CallLedger, minutes: int = 1, now: datetime | None = None) -> dict:
    """The last minutes in counts and milliseconds. No call id, no language, no word a caller said."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(minutes=minutes)).isoformat()
    events = [(r[2], r[3], ledger._read(r)) for r in ledger._rows(
        "SELECT seq, ts, call_id, event, payload, hash FROM events WHERE ts>? ORDER BY seq", (since,))]
    n: Counter = Counter()
    first_audio, engine = [], []
    for _, ev, p in events:
        n["Turns"] += ev == "turn" and p.get("role") == "caller"
        n["Refusals"] += ev == "gate_decision" and p.get("kind") == "DENIED"
        n["Transfers"] += ev == "handoff"
        n["SecurityEvents"] += ev == "security_event"
        n["AiCalls"] += ev == "llm_turn"
        n["SpeechErrors"] += ev == "voice_metric" and p.get("name") == "stt_error"
        if ev == "latency":
            if p.get("first_audio_ms") is not None and (p.get("think_ms") is None or float(p["think_ms"]) >= 5):
                first_audio.append(float(p["first_audio_ms"]))      # the stored welcome plays in 5 ms and would hide a slow reply
            engine += [float(p["engine"])] if p.get("engine") is not None else []
    out = {"Up": 1, "Calls": len({c for c, ev, _ in events if ev == "turn"}),
           **{k: int(n[k]) for k in ("Turns", "Refusals", "Transfers", "SecurityEvents", "AiCalls", "SpeechErrors")}}
    for key, values in (("FirstAudioP95Ms", first_audio), ("EngineP95Ms", engine)):
        if values:
            out[key] = round(_p95(values), 1)
    return out
