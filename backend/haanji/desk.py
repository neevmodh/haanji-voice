"""Agent desk: the queue of transferred calls, built only from the call ledger.

A transfer writes a `handoff` event with the context packet. Agents then add `desk_action`
events (accepted, resolved, with a note). Nothing is edited in place, so the queue and its
history are as auditable as the call itself. Priority puts fraud, locked or frustrated
callers first, then the longest waiting.
"""
from __future__ import annotations

from datetime import datetime, timezone

ACTIONS = {"accept": "accepted", "resolve": "resolved"}
URGENT_DEPTS = {"FRAUD"}


def _age_s(ts: str, now: datetime) -> int:
    return max(0, int((now - datetime.fromisoformat(ts)).total_seconds()))


def priority(packet: dict) -> int:
    score = 0
    if packet.get("department") in URGENT_DEPTS:
        score += 100
    if "lock" in packet.get("reason", "") or "fraud" in packet.get("reason", ""):
        score += 40
    score += int(float(packet.get("frustration", 0)) * 30)
    if packet.get("verified"):
        score += 5   # already verified: the agent can act without asking again
    return score


def queue(events: list[dict], now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    items: dict[str, dict] = {}
    for e in events:
        cid = e["call_id"]
        if e["event"] == "handoff":
            p = e["payload"]
            items[cid] = {**p, "queued_at": e["ts"], "status": "queued", "history": [],
                          "priority": priority(p)}
        elif e["event"] == "desk_action" and cid in items:
            it = items[cid]
            it["status"] = ACTIONS.get(e["payload"].get("action"), it["status"])
            it["history"].append({"ts": e["ts"], "agent": e["payload"].get("agent"),
                                  "action": e["payload"].get("action"), "note": e["payload"].get("note", "")})
    out = []
    for it in items.values():
        it["waiting_s"] = _age_s(it["queued_at"], now) if it["status"] == "queued" else 0
        out.append(it)
    order = {"queued": 0, "accepted": 1, "resolved": 2}
    out.sort(key=lambda i: (order[i["status"]], -i["priority"], -i["waiting_s"]))
    return out


def stats(items: list[dict]) -> dict:
    by = {"queued": 0, "accepted": 0, "resolved": 0}
    for i in items:
        by[i["status"]] += 1
    waits = [i["waiting_s"] for i in items if i["status"] == "queued"]
    return {**by, "longest_wait_s": max(waits, default=0)}


def record(ledger, items: list[dict], call_id: str, action: str, agent: str, note: str = "") -> dict:
    """Append an agent action. Only legal moves: queued→accepted→resolved (or queued→resolved)."""
    if action not in ACTIONS:
        raise ValueError("unknown action")
    cur = next((i for i in items if i["call_id"] == call_id), None)
    if not cur:
        raise LookupError("no such transfer")
    if cur["status"] == "resolved" or (action == "accept" and cur["status"] != "queued"):
        raise ValueError(f"cannot {action} a call that is {cur['status']}")
    ledger.append("desk_action", {"call_id": call_id, "action": action, "agent": agent[:40], "note": note[:300]})
    return {"call_id": call_id, "status": ACTIONS[action]}
