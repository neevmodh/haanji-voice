"""Contact-centre analytics computed only from the call ledger.

Answers the questions a service manager asks: how many calls HaanJi resolved on its own,
where callers were transferred and why, what people asked that HaanJi couldn't answer,
which journeys cause friction, the language mix, security events and latency. Free text
in the ledger is already redacted, so nothing here exposes account data.
"""
from __future__ import annotations

import os
import statistics
from collections import Counter, defaultdict

FRICTION_CLARIFY = 3   # clarifications in one call that count as friction
FRICTION_TURNS = 8     # caller turns in one call that count as friction


# Sarvam's published production targets (docs.sarvam.ai, LiveKit best practices): (good, acceptable) in ms.
# stt = transcription delay, tts = time to first synthesised audio (here the whole first sentence, so stricter than
# "first byte"), first_audio_ms = turn latency on the streaming path.
LATENCY_TARGETS = {"stt": ("p95", 400, 700), "tts": ("p95", 350, 600),
                   "first_audio_ms": ("p50", 900, 1400)}
TURN_P95_TARGET = (1800, 2500)


def latency_status(lat: dict) -> dict:
    """good / acceptable / over for each measured stage against Sarvam's targets; absent when nothing was measured.
    Percentiles only, never averages."""
    out = {}
    for k, (q, good, ok) in LATENCY_TARGETS.items():
        row = lat.get(k)
        if row and row.get(q) is not None:
            v = row[q]
            out[k] = {"metric": q, "value": v, "good": good, "acceptable": ok,
                      "status": "good" if v < good else "acceptable" if v < ok else "over"}
    fa = lat.get("first_audio_ms")
    if fa and fa.get("p95") is not None:
        good, ok = TURN_P95_TARGET
        out["first_audio_ms_p95"] = {"metric": "p95", "value": fa["p95"], "good": good, "acceptable": ok,
                                     "status": "good" if fa["p95"] < good else "acceptable" if fa["p95"] < ok else "over"}
    return out


TURN_METRICS = ("backchannel_ignored", "echo_dropped", "barge_in_server_ms", "false_interruption", "turn_held",
                "stt_reconnect", "stt_error", "caller_away")


def turn_taking(counts: Counter) -> dict:
    """Counts of what the turn manager did, and the false-interruption rate: a stop that was not a real interruption,
    out of all stops (Sarvam's targets: under 2% good, under 5% acceptable)."""
    stops = counts["barge_in_server_ms"] + counts["false_interruption"]
    rate = _pct(counts["false_interruption"], stops) if stops else None
    return {"interruptions_handled": counts["barge_in_server_ms"], "backchannels_ignored": counts["backchannel_ignored"],
            "echo_dropped": counts["echo_dropped"], "false_interruptions": counts["false_interruption"],
            "false_interruption_pct": rate,
            "false_interruption_status": None if rate is None else "good" if rate < 2 else "acceptable" if rate < 5 else "over",
            "unfinished_sentences_held": counts["turn_held"], "speech_reconnects": counts["stt_reconnect"],
            "speech_errors": counts["stt_error"], "callers_away": counts["caller_away"]}


def _pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def _p(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return round(v[int(q * (len(v) - 1))], 1)


# How each kind of model call reports its outcome, mapped to one vocabulary: ok, rejected, timeout.
_OK = {"accepted", "adopted", "kept_rules", "selected", "none"}
_TIMEOUT = {"timeout", "no_answer"}


def _llm_kind(p: dict) -> str:
    return {"understand": "understand", "phrase": "phrase", "kb_select": "select"}.get(p.get("kind", ""), "other")


def _llm_verdict(p: dict) -> str:
    v = p.get("verdict") or p.get("outcome") or ""
    return "ok" if v in _OK else "timeout" if v in _TIMEOUT else "rejected"


def _llm_changed(p: dict) -> bool:
    if "changed" in p:
        return bool(p["changed"])
    if p.get("kind") == "phrase":
        return p.get("verdict") == "accepted"
    if p.get("kind") == "kb_select":     # the model's card differs from what lexical search would have answered
        lex = (p.get("lexical") or [[None]])[0][0] if p.get("lexical") else None
        return p.get("outcome") in ("selected", "none") and p.get("chosen") != lex
    return False


def ai_usage(events: list[dict], price_per_1k_inr: float = 0.0) -> dict:
    """What the model did: calls, how often it changed the result, guard rejections by reason, time added and cost.
    Cost is tokens x a configured price (docs/ops.md); calls whose provider reported no usage are counted but not priced."""
    llm = [e for e in events if e["event"] == "llm_turn" and e["call_id"] != "-"]
    turns = Counter(e["call_id"] for e in events if e["event"] == "turn" and e["payload"].get("role") == "caller")
    by_kind: dict[str, dict] = defaultdict(lambda: {"calls": 0, "ok": 0, "rejected": 0, "timeout": 0, "changed": 0, "ms": [], "tokens": 0})
    reasons: Counter = Counter()
    for e in llm:
        p = e["payload"]
        k = by_kind[_llm_kind(p)]
        v = _llm_verdict(p)
        k["calls"] += 1
        k[v] += 1
        k["changed"] += _llm_changed(p)
        if p.get("ms") is not None:
            k["ms"].append(float(p["ms"]))
        k["tokens"] += int(p.get("tokens") or 0)
        if v == "rejected":
            reasons[(p.get("reason") or p.get("outcome") or "unknown").split(":")[0][:40]] += 1
    calls_with = {e["call_id"] for e in llm}
    total = len(llm)
    tokens = sum(k["tokens"] for k in by_kind.values())
    return {
        "llm_calls": total, "calls_using_llm": len(calls_with),
        "llm_calls_per_call": round(total / len(turns), 2) if turns else 0.0,
        "pct_calls_using_llm": _pct(len(calls_with & set(turns)), len(turns)),
        "rejection_rate_pct": _pct(sum(k["rejected"] for k in by_kind.values()), total),
        "rejections_by_reason": dict(reasons.most_common()),
        "by_kind": {n: {"calls": k["calls"], "ok": k["ok"], "rejected": k["rejected"], "timeout": k["timeout"],
                        "changed": k["changed"], "ms_p50": _p(k["ms"], 0.5), "ms_p95": _p(k["ms"], 0.95), "tokens": k["tokens"]}
                    for n, k in by_kind.items()},
        "tokens": tokens,
        "est_inr_per_call": round(tokens / 1000 * price_per_1k_inr / len(turns), 4) if turns and price_per_1k_inr else None,
    }


def speech_cost(events: list[dict], inr_per_1k_chars: float, inr_per_minute: float) -> dict:
    """An estimate of the speech cost of a call, from what was written down: the characters HaanJi spoke, and the minutes on
    the line (14 characters a second for both sides, 2 seconds between turns). Not a bill: phone line and hosting are not in it."""
    said, heard, turns, ids = 0, 0, 0, set()
    for e in events:
        if e["event"] != "turn" or e["call_id"] == "-":
            continue
        n = len(e["payload"].get("text") or "")
        if e["payload"].get("role") == "agent":
            said += n
        else:
            heard, turns = heard + n, turns + 1
            ids.add(e["call_id"])
    if not ids:
        return {"chars_per_call": None, "est_inr_per_call": None}
    minutes = (said + heard) / 14 / 60 + turns * 2 / 60
    return {"chars_per_call": round(said / len(ids)), "minutes_per_call": round(minutes / len(ids), 1), "inr_per_1k_chars": inr_per_1k_chars, "inr_per_minute": inr_per_minute,
            "est_inr_per_call": round((said / 1000 * inr_per_1k_chars + minutes * inr_per_minute) / len(ids), 2)}


def cost_summary(speech: dict, ai: dict, calls: int, resolved: int, transferred: int) -> dict:
    """Speech plus priced AI use. Calls that went to a person are paid for by the ones HaanJi finished alone; calls that were
    simply left (a test, a closed browser tab) are in neither. Uses the average cost of a call."""
    known = [x for x in (speech.get("est_inr_per_call"), ai.get("est_inr_per_call")) if x is not None]
    total = sum(known) * (resolved + transferred) if known else None
    return {"est_inr_per_call": round(sum(known), 2) if known else None,
            "est_inr_per_resolved_call": round(total / resolved, 2) if known and resolved else None,
            "tokens_per_call": round(ai["tokens"] / calls) if calls else None, "ai_priced": ai.get("est_inr_per_call") is not None}


def compute(events: list[dict]) -> dict:
    calls: dict[str, dict] = defaultdict(lambda: {
        "intents": [], "langs": Counter(), "clarify": 0, "caller_turns": 0, "outcome": "open",
        "handoff": None, "actions": 0, "denied": 0, "security": 0, "verify_fail": 0})
    unresolved, lat, barge, barge_srv, fillers = [], defaultdict(list), [], [], 0
    security = Counter()
    turn_metrics: Counter = Counter()
    desk: dict[str, Counter] = defaultdict(Counter)       # by specialist: calls taken, offers made, yes, no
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
        elif ev == "specialist" and p.get("to"):
            desk[p["to"]]["taken"] += 1
        elif ev == "offer" and p.get("specialist"):
            desk[p["specialist"]][{"made": "offers", "yes": "yes", "no": "no"}.get(p.get("answer"), "other")] += 1
        elif ev == "call_closed":
            c["outcome"] = p.get("outcome", "closed")
        elif ev == "unresolved":
            unresolved.append({"text": p.get("text", ""), "lang": p.get("lang", "?"), "call_id": cid})
        elif ev == "latency":
            for k in ("stt", "engine", "tts", "first_audio_ms", "since_last_word_ms", "listen_ms", "think_ms", "voice_ms"):
                if p.get(k) is not None:
                    lat[k].append(float(p[k]))
        elif ev == "voice_metric" and p.get("name") == "barge_in_stop_ms":
            barge.append(float(p["value"]))
        elif ev == "voice_metric" and p.get("name") == "barge_in_server_ms":
            barge_srv.append(float(p["value"]))
        elif ev == "voice_metric" and p.get("name") == "filler_played":
            fillers += 1
        if ev == "voice_metric" and p.get("name") in TURN_METRICS:
            turn_metrics[p["name"]] += 1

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

    # list prices from docs/business-case.md; set these when the contract says something else
    speech = speech_cost(events, float(os.environ.get("VOICE_PRICE_INR_PER_1K_CHARS") or 2), float(os.environ.get("LISTEN_PRICE_INR_PER_MINUTE") or 0.49))
    ai = ai_usage(events, float(os.environ.get("LLM_PRICE_INR_PER_1K_TOKENS", "0") or 0))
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
        "specialists": [{"id": sid, **{k: d[k] for k in ("taken", "offers", "yes", "no")}}
                        for sid, d in sorted(desk.items(), key=lambda x: -x[1]["taken"])],
        "security": {"events": sum(security.values()), "by_kind": dict(security),
                     "gate_denials": sum(c["denied"] for c in calls.values()),
                     "calls_with_failed_verification": sum(bool(c["verify_fail"]) for c in calls.values())},
        "latency_ms": {k: {"p50": _p(v, 0.5), "p90": _p(v, 0.9), "p95": _p(v, 0.95), "p99": _p(v, 0.99), "n": len(v)} for k, v in lat.items()},
        "latency_vs_targets": latency_status({k: {"p50": _p(v, 0.5), "p95": _p(v, 0.95)} for k, v in lat.items()}),
        "barge_in_stop_ms": {"p50": _p(barge, 0.5), "p95": _p(barge, 0.95), "n": len(barge)},
        "barge_in_server_ms": {"p50": _p(barge_srv, 0.5), "p95": _p(barge_srv, 0.95), "n": len(barge_srv)},
        "fillers_played": fillers,
        "turn_taking": turn_taking(turn_metrics),
        "speech": speech, "ai": ai, "cost": cost_summary(speech, ai, n, outcomes["resolved"], outcomes["transferred"]),
    }
