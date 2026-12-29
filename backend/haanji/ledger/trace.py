"""What happened inside each turn of a call, for engineers: every AI step with its model, time, tokens and price, every
decision of the Policy Gate, and how long the caller waited. Read from the call's sealed records; nothing extra runs on a call.

`otlp` gives the same call as an OpenTelemetry trace (OTLP JSON), with the names of the GenAI conventions, so that a bank can
open it in the monitoring it already has (Jaeger, Grafana Tempo). It holds no word that was spoken.
"""
from __future__ import annotations

import hashlib
import statistics
from datetime import datetime

from haanji.call_record import check, step, understood
from haanji.ledger import cost
from haanji.ledger.calls import wait_ms

STEPS = {"understand": "Understand", "understand_waiting": "Understand", "kb_select": "Pick the fact card", "check": "Check the reply",
         "write": "Word the reply", "phrase": "Word the reply", "chat": "Small talk", "summary": "Summary for staff"}
_CHANGED = {"adopted", "selected", "second_voice", "reroute", "no_fact", "product", "general", "accepted"}
_FAILED = {"no_answer", "timeout", "invalid", "refused", "not_offered", "rejected"}


def _ms(ts: str, t0: datetime) -> int:
    return round((datetime.fromisoformat(ts) - t0).total_seconds() * 1000)


def _step(e: dict, t0: datetime, prices: dict) -> dict:
    p, end = e["payload"], _ms(e["ts"], t0)
    ms = round(float(p.get("ms") or 0))
    kind = p.get("kind") or ("phrase" if "verdict" in p else "understand")
    outcome = str(p.get("outcome") or p.get("verdict") or "")
    inr, counted = cost._model_inr(p, prices)
    return {"kind": kind, "name": STEPS.get(kind, kind.replace("_", " ").capitalize()), "model": str(p.get("model") or ""), "ms": ms,
            "from": end - ms, "to": end, "outcome": outcome, "tone": "ok" if outcome in _CHANGED | {"ok"} else "stop" if outcome in _FAILED else "plain",
            "card": p.get("chosen"), "cards_seen": p.get("n_candidates"), "confidence": p.get("confidence"),
            "tokens_in": p.get("tokens_in"), "tokens_out": p.get("tokens_out"), "tokens": p.get("tokens"), "inr": round(inr, 4), "counted": counted}


def build(events: list[dict], prices: dict = cost.PRICES) -> dict:
    """Turns, newest last. A turn begins with the first thing that happens after HaanJi's last reply."""
    if not events:
        return {"turns": [], "steps": [], "cost": None}
    t0 = datetime.fromisoformat(events[0]["ts"])
    turns: list[dict] = []
    cur: dict | None = None

    def turn() -> dict:
        nonlocal cur
        if cur is None or cur["replied"]:
            cur = {"n": len(turns), "at": 0, "asked": None, "heard": None, "lang": None, "reply": None, "move": None, "sources": [], "steps": [], "checks": [],
                   "specialist": None, "wait_ms": None, "listen_ms": None, "think_ms": None, "voice_ms": None, "chars": 0, "replied": False}
            turns.append(cur)
        return cur

    later = []
    for e in events:
        p, ev = e["payload"], e["event"]
        if ev == "llm_turn" and p.get("kind") == "summary":
            later.append(_step(e, t0, prices))
        elif ev == "llm_turn":
            turn()["steps"].append(_step(e, t0, prices))
        elif ev == "turn" and p.get("role") == "caller":
            turn().update(heard=p.get("text", ""), asked=understood(p.get("intent")), lang=p.get("lang"), at=_ms(e["ts"], t0))
        elif ev == "turn":
            t = turn()
            t.update(reply=p.get("text", ""), move=p.get("move"), replied=True, at=t["at"] or _ms(e["ts"], t0), chars=len(p.get("text") or ""),
                     sources=["Simulated bank record" if s == "SIMULATED_CBS" else s for s in p.get("citations") or []])
        elif ev == "gate_decision":
            turn()["checks"].append({"tier": p.get("tier"), "tool": p.get("tool"), "kind": p.get("kind"), **check(p)})
        elif ev == "security_event":
            turn()["checks"].append({"tier": None, "tool": None, "kind": "SECURITY", "tone": "stop", "text": step(e)["text"]})
        elif ev == "specialist":
            turn()["specialist"] = p.get("to")
        elif ev == "latency" and turns:                       # written once the voice has started: it belongs to the last reply
            turns[-1].update(wait_ms=wait_ms(p), **{k: p.get(k) for k in ("listen_ms", "think_ms", "voice_ms")})
    steps = [s for t in turns for s in t["steps"]]
    price = cost.shown(events, prices)
    speak = price["speaking"] / price["characters"] if price["characters"] else 0
    for t in turns:
        t["models_inr"] = round(sum(s["inr"] for s in t["steps"]), 4)
        t["voice_inr"] = round(t["chars"] * speak, 4) if price["voice"] else 0
        del t["replied"], t["chars"]
    waits = [t["wait_ms"] for t in turns if t["wait_ms"] is not None and t["heard"] is not None]
    named = {}
    for s in steps:
        named.setdefault(s["name"], []).append(s)
    return {"turns": turns, "cost": price, "later": later,
            "middle_wait_ms": round(statistics.median(waits)) if waits else None, "slowest_wait_ms": max(waits, default=None),
            "steps": [{"name": n, "calls": len(x), "middle_ms": round(statistics.median(s["ms"] for s in x)), "models": sorted({s["model"] for s in x if s["model"]}),
                       "inr": round(sum(s["inr"] for s in x), 4)} for n, x in named.items()]}


# ------------------------------------------------------------------ OpenTelemetry
def _attrs(d: dict) -> list[dict]:
    def value(v):
        return {"boolValue": v} if isinstance(v, bool) else {"intValue": str(v)} if isinstance(v, int) else {"doubleValue": v} if isinstance(v, float) else {"stringValue": str(v)}
    return [{"key": k, "value": value(v)} for k, v in d.items() if v is not None]


def otlp(events: list[dict]) -> dict:
    """The call as one OTLP trace: the call, its turns, and the AI steps and decisions inside them. Times and names only."""
    t0 = datetime.fromisoformat(events[0]["ts"])
    base, call_id = int(t0.timestamp() * 1000), events[0]["call_id"]
    trace_id, spans = hashlib.sha256(call_id.encode()).hexdigest()[:32], []

    def span(name: str, a: int, b: int, parent: str | None = None, **attrs) -> str:
        sid = hashlib.sha256(f"{call_id}/{len(spans)}".encode()).hexdigest()[:16]
        spans.append({"traceId": trace_id, "spanId": sid, **({"parentSpanId": parent} if parent else {}), "name": name, "kind": 3 if "gen_ai.request.model" in attrs else 1,
                      "startTimeUnixNano": str((base + a) * 1_000_000), "endTimeUnixNano": str((base + max(a, b)) * 1_000_000),
                      "attributes": _attrs(attrs), "status": {}})
        return sid

    data = build(events)
    root = span("haanji.call", 0, _ms(events[-1]["ts"], t0), **{"haanji.records": len(events), "haanji.cost_inr": data["cost"]["inr"]})
    for t in data["turns"]:
        starts = [t["at"], *(s["from"] for s in t["steps"])]
        ends = [t["at"], *(s["to"] for s in t["steps"])]
        end = max(max(ends), min(starts) + (t["wait_ms"] or 0))
        one = span("haanji.turn", min(starts), end, root, **{"haanji.turn": t["n"], "haanji.topic": t["asked"], "haanji.language": t["lang"], "haanji.move": t["move"],
                                                              "haanji.wait_ms": t["wait_ms"], "haanji.listen_ms": t["listen_ms"], "haanji.voice_ms": t["voice_ms"]})
        for s in t["steps"]:
            span(f"{s['kind']} {s['model']}".strip(), s["from"], s["to"], one, **{
                "gen_ai.operation.name": "chat", "gen_ai.request.model": s["model"], "gen_ai.usage.input_tokens": s["tokens_in"], "gen_ai.usage.output_tokens": s["tokens_out"],
                "haanji.outcome": s["outcome"], "haanji.fact_card": s["card"], "haanji.cost_inr": s["inr"]})
        for c in t["checks"]:
            span("policy_gate", t["at"], t["at"], one, **{"haanji.decision": c["kind"], "haanji.tool": c["tool"], "haanji.tier": c["tier"]})
    return {"resourceSpans": [{"resource": {"attributes": _attrs({"service.name": "haanji"})}, "scopeSpans": [{"scope": {"name": "haanji.ledger"}, "spans": spans}]}]}
