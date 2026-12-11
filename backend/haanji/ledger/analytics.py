"""Contact-centre analytics computed only from the call ledger.

Answers the questions a service manager asks: how many calls HaanJi resolved on its own,
where callers were transferred and why, what people asked that HaanJi couldn't answer,
which journeys cause friction, the language mix, security events and latency. Free text
in the ledger is already redacted, so nothing here exposes account data.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict

FRICTION_CLARIFY = 3   # clarifications in one call that count as friction
FRICTION_TURNS = 8     # caller turns in one call that count as friction


def _pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def _p(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return round(v[int(q * (len(v) - 1))], 1)


def compute(events: list[dict]) -> dict:
    calls: dict[str, dict] = defaultdict(lambda: {
        "intents": [], "langs": Counter(), "clarify": 0, "caller_turns": 0, "outcome": "open",
        "handoff": None, "actions": 0, "denied": 0, "security": 0, "verify_fail": 0})
    unresolved, lat, barge, barge_srv, fillers = [], defaultdict(list), [], [], 0
    security = Counter()
    for e in events:
        p, cid, ev = e["payload"], e["call_id"], e["event"]
        if cid == "-":
            continue
        c = calls[cid]
        if ev == "turn" and p.get("role") == "caller":
            c["caller_turns"] += 1
            c["langs"][p.get("lang", "?")] += 1
            if p.get("intent") not in (None, "unknown", "digits", "greeting", "thanks", "goodbye"):
                c["intents"].append(p["intent"])
        elif ev == "turn" and p.get("role") == "agent":
            c["clarify"] += p.get("move") == "CLARIFY"
            c["actions"] += p.get("move") == "ACT"
        elif ev == "gate_decision" and p.get("kind") == "DENIED":
            c["denied"] += 1
            if p.get("reason") in ("verification failed", "wrong one-time code", "one-time code expired"):
                c["verify_fail"] += 1
        elif ev == "security_event":
            c["security"] += 1
            security[p.get("kind") or p.get("type") or "social_engineering"] += 1
        elif ev == "handoff":
            c["handoff"] = p
        elif ev == "call_closed":
            c["outcome"] = p.get("outcome", "closed")
        elif ev == "unresolved":
            unresolved.append({"text": p.get("text", ""), "lang": p.get("lang", "?"), "call_id": cid})
        elif ev == "latency":
            for k in ("stt", "engine", "tts", "first_audio_ms"):
                if p.get(k) is not None:
                    lat[k].append(float(p[k]))
        elif ev == "voice_metric" and p.get("name") == "barge_in_stop_ms":
            barge.append(float(p["value"]))
        elif ev == "voice_metric" and p.get("name") == "barge_in_server_ms":
            barge_srv.append(float(p["value"]))
        elif ev == "voice_metric" and p.get("name") == "filler_played":
            fillers += 1

    calls = {k: v for k, v in calls.items() if v["caller_turns"]}
    n = len(calls)
    outcomes = Counter(c["outcome"] for c in calls.values())
    closed = outcomes["resolved"] + outcomes["transferred"]
    depts = Counter(c["handoff"]["department"] for c in calls.values() if c["handoff"])
    reasons = Counter(c["handoff"]["reason"].split(":")[0] for c in calls.values() if c["handoff"])
    langs = Counter(c["langs"].most_common(1)[0][0] for c in calls.values() if c["langs"])
    intents = Counter(i for c in calls.values() for i in dict.fromkeys(c["intents"]))

    # friction by journey: first real intent of the call
    by_journey: dict[str, list[dict]] = defaultdict(list)
    for c in calls.values():
        by_journey[c["intents"][0] if c["intents"] else "unclear"].append(c)
    friction = []
    for j, cs in by_journey.items():
        hard = [c for c in cs if c["clarify"] >= FRICTION_CLARIFY or c["caller_turns"] >= FRICTION_TURNS
                or c["verify_fail"] or (c["handoff"] and "understand" in c["handoff"]["reason"])]
        friction.append({
            "journey": j, "calls": len(cs),
            "avg_turns": round(statistics.mean(c["caller_turns"] for c in cs), 1),
            "avg_clarifications": round(statistics.mean(c["clarify"] for c in cs), 1),
            "transferred_pct": _pct(sum(c["outcome"] == "transferred" for c in cs), len(cs)),
            "high_friction_pct": _pct(len(hard), len(cs)),
        })
    friction.sort(key=lambda f: (-f["high_friction_pct"], -f["transferred_pct"], -f["calls"]))

    return {
        "calls": n,
        "outcomes": dict(outcomes),
        "containment_pct": _pct(outcomes["resolved"], closed),
        "actions_completed": sum(c["actions"] for c in calls.values()),
        "transfers_by_department": dict(depts.most_common()),
        "transfer_reasons": dict(reasons.most_common()),
        "language_mix": dict(langs.most_common()),
        "top_intents": dict(intents.most_common(10)),
        "unresolved_needs": unresolved[-25:][::-1],
        "unresolved_count": len(unresolved),
        "friction_by_journey": friction,
        "security": {"events": sum(security.values()), "by_kind": dict(security),
                     "gate_denials": sum(c["denied"] for c in calls.values()),
                     "calls_with_failed_verification": sum(bool(c["verify_fail"]) for c in calls.values())},
        "latency_ms": {k: {"p50": _p(v, 0.5), "p95": _p(v, 0.95), "n": len(v)} for k, v in lat.items()},
        "barge_in_stop_ms": {"p50": _p(barge, 0.5), "p95": _p(barge, 0.95), "n": len(barge)},
        "barge_in_server_ms": {"p50": _p(barge_srv, 0.5), "p95": _p(barge_srv, 0.95), "n": len(barge_srv)},
        "fillers_played": fillers,
    }
