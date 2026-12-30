"""Agent desk: the queue of transferred calls, built only from the call ledger.

A transfer writes a `handoff` event with the context packet. Agents then add `desk_action`
events (accepted, resolved, with a note). Nothing is edited in place, so the queue and its
history are as auditable as the call itself. Priority puts fraud, locked or frustrated
callers first, then the longest waiting.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from haanji.call_record import understood
from haanji.dialogue import summary
from haanji.ledger import cost

IST = timezone(timedelta(hours=5, minutes=30))
ACTIONS = {"accept": "accepted", "resolve": "resolved"}
URGENT_DEPTS = {"FRAUD"}
# Our own targets for picking up a call, in seconds; the bank sets the real ones.
ANSWER_WITHIN_S, URGENT_WITHIN_S = 300, 60
TYPED_STAYS = timedelta(hours=1)


def _seconds(a: str, b: str) -> int:
    return max(0, int((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()))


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


def timeline_step(e: dict) -> str | None:
    """One short line for a ledger event, built only from fields the ledger already holds (no model, no free text)."""
    p, ev = e["payload"], e["event"]
    if ev == "turn" and p.get("role") == "caller":
        return f"caller asked: {p.get('intent') or 'unclear'}"
    if ev == "turn":
        return f"HaanJi: {p.get('move', '?')}"
    if ev == "gate_decision":
        return f"gate: {p.get('kind')} {p.get('tool') or ''}".strip() + (f" ({p['reason']})" if p.get("reason") else "")
    if ev == "security_event":
        return f"security: {p.get('kind') or p.get('type') or 'event'}"
    return None


def queue(events: list[dict], now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    items: dict[str, dict] = {}
    steps: dict[str, list[str]] = {}
    whole: dict[str, list[dict]] = {}
    for e in events:
        cid = e["call_id"]
        whole.setdefault(cid, []).append(e)
        line = timeline_step(e)
        if line:
            steps.setdefault(cid, []).append(line)
        if e["event"] == "handoff":
            p = e["payload"]
            items[cid] = {**p, "queued_at": e["ts"], "status": "queued", "history": [],
                          "priority": priority(p), "agent": None, "answered_s": None, "handled_s": None, "callback": False,
                          "target_s": URGENT_WITHIN_S if priority(p) >= 40 else ANSWER_WITHIN_S}
        elif e["event"] == "transfer_result" and cid in items:
            items[cid]["callback"] = not e["payload"].get("answered")
        elif e["event"] == "desk_action" and cid in items:
            it = items[cid]
            it["status"] = ACTIONS.get(e["payload"].get("action"), it["status"])
            if it["answered_s"] is None:
                it["answered_s"], it["_from"] = _seconds(it["queued_at"], e["ts"]), e["ts"]
            it["agent"] = e["payload"].get("agent") or it["agent"]
            if it["status"] == "resolved" and it["_from"] != e["ts"]:       # closed without being taken first: no handling time
                it["handled_s"] = _seconds(it["_from"], e["ts"])
            it["history"].append({"ts": e["ts"], "agent": e["payload"].get("agent"),
                                  "action": e["payload"].get("action"), "note": e["payload"].get("note", "")})
    out = []
    for cid, it in items.items():
        it["timeline"] = steps.get(cid, [])[-30:]
        it["about"] = next((w for i in reversed(it.get("intents") or []) if i != "human" and (w := understood(i))), "")
        it["cost"], it["ai_summary"] = cost.shown(whole[cid]), summary.stored(whole[cid])
    for it in items.values():
        it["waiting_s"] = _age_s(it["queued_at"], now) if it["status"] == "queued" else 0
        it.pop("_from", None)
        it["late"] = (it["waiting_s"] if it["answered_s"] is None else it["answered_s"]) > it["target_s"]
        out.append(it)
    order = {"queued": 0, "accepted": 1, "resolved": 2}
    out.sort(key=lambda i: (order[i["status"]], -i["priority"], -i["waiting_s"]))
    return out


def spoken(items: list[dict], typed: set[str], now: datetime | None = None) -> list[dict]:
    """The desk without old transfers from calls that were only typed. A new one stays for an hour, so that a caller
    who types because the microphone fails still reaches a person."""
    since = (now or datetime.now(timezone.utc)) - TYPED_STAYS
    return [i for i in items if i["call_id"] not in typed or datetime.fromisoformat(i["queued_at"]) > since]


def leads(events: list[dict]) -> list[dict]:
    """Callers who said yes to a contact about a product, newest first. Written only by the Policy Gate."""
    out: dict[tuple, dict] = {}
    for e in events:
        p = e["payload"]
        if e["event"] == "lead":
            out[(e["call_id"], p["ref_id"])] = {**p, "at": e["ts"]}
        elif e["event"] == "lead_time" and (e["call_id"], p.get("ref_id")) in out:
            out[(e["call_id"], p["ref_id"])]["preferred_time"] = p["preferred_time"]
    return sorted(out.values(), key=lambda x: x["at"], reverse=True)


def stats(items: list[dict]) -> dict:
    by = {"queued": 0, "accepted": 0, "resolved": 0}
    for i in items:
        by[i["status"]] += 1
    waits = [i["waiting_s"] for i in items if i["status"] == "queued"]
    answered = [i for i in items if i["answered_s"] is not None]
    handled = [i["handled_s"] for i in items if i["handled_s"] is not None]
    return {**by, "longest_wait_s": max(waits, default=0), "late_now": sum(i["late"] for i in items if i["status"] == "queued"),
            "in_time_pct": round(100 * sum(not i["late"] for i in answered) / len(answered)) if answered else None,
            "avg_handled_s": round(sum(handled) / len(handled)) if handled else None}


def spending(events: list[dict]) -> dict:
    """What the AI of all heard voice calls cost: today (Indian time), and on average. An estimate at list prices, not a bill."""
    rows = [r for r in cost.by_call(events) if not r["test"]]
    day = datetime.now(IST).date()
    today = [r for r in rows if datetime.fromisoformat(r["started"] + "+00:00").astimezone(IST).date() == day]
    return {"all": cost.summary(rows), "today": cost.summary(today), "today_inr": round(sum(r["inr"] for r in today), 2),
            "target": cost.PRICES["target_inr_per_minute"]}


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
