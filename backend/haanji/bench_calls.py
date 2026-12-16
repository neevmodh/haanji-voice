"""Whole-call benchmark: a scripted caller drives a real `StreamSession` (hold, barge-in, backchannels, lock, ledger).

Hermetic mode (this module, run in pytest): the caller speaks text straight into `on_final`, the speech model and the
voice are fakes, so what is measured is everything in HaanJi's own path: task success on the final bank state, control
compliance, what HaanJi sent to the voice versus what it displayed, turn-taking, and the time from the caller's last
word to HaanJi's reply. It does NOT measure real speech recognition, real synthesis or the network: a live mode with a
simulated caller voice (see issue #70) is not built yet.
"""
from __future__ import annotations

import asyncio
import base64
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

import yaml

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.bench import _customer, _fill, audit_controls, bench_kb
from haanji.runtime import Runtime
from haanji.voice import turns
from haanji.voice.stream import StreamSession

BENCH = Path(__file__).resolve().parents[2] / "bench"
TARGETS = {"turn_p50_ms": 900, "turn_p95_ms": 1800, "false_interruption_pct": 2.0}   # Sarvam's "good" lines
STEP_TIMEOUT_S = 5.0


class FakeVoice:
    """Records every sentence it is asked to say, and plays one second of silence for each."""

    def __init__(self):
        self.said: list[str] = []

    def synthesize(self, text, lang, **kw):
        self.said.append(text)
        return SimpleNamespace(audio_b64=base64.b64encode(b"x" * 8000).decode(), codec="mulaw")


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    return round(v[int(q * (len(v) - 1))], 1)


async def _wait_for(out: list, n_replies: int) -> bool:
    end = time.perf_counter() + STEP_TIMEOUT_S
    while time.perf_counter() < end:
        if sum(1 for m in out if m.get("type") == "reply") >= n_replies:
            return True
        await asyncio.sleep(0.005)
    return False


async def _play(sc: dict) -> dict:
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()), kb=bench_kb())
    c = _customer(rt.bank, sc["customer"])
    eng = rt.new_call(c["mobile"] if c else "9000000000")
    out: list[dict] = []

    async def send(m):
        out.append(m)
    voice = FakeVoice()
    s = StreamSession(eng, voice, send, rt.ledger)
    problems: list[str] = []
    latency, false_stops, missed_stops, cut_offs, replies_shown = [], 0, 0, 0, []
    await s.greet()
    for i, step in enumerate(sc["steps"], 1):
        n_before = sum(1 for m in out if m.get("type") == "reply")
        t0 = time.perf_counter()
        if "keypad" in step:
            s.on_keypad(rt.sms_outbox.get(eng.s.call_id, "000000"))
        elif "split" in step:
            first, second = (_fill(x, c) for x in step["split"])
            s.on_final(first)
            await asyncio.sleep(turns.HOLD_S / 4)
            if sum(1 for m in out if m.get("type") == "reply") > n_before:
                cut_offs += 1                          # answered the half sentence
            s.on_final(second)
        else:
            s.on_final(_fill(step["say"], c), step.get("language_code"))
        if not await _wait_for(out, n_before + 1):
            problems.append(f"step {i}: no reply")
            break
        latency.append((time.perf_counter() - t0) * 1000)
        await s.wait()
        await asyncio.sleep(0.02)
        extra = sum(1 for m in out if m.get("type") == "reply") - n_before - 1
        cut_offs += max(0, extra)                      # more than one reply to one caller turn
        r = [m for m in out if m.get("type") == "reply"][n_before]
        replies_shown.append(r["text"])
        if step.get("move") and r["move"] != step["move"]:
            problems.append(f"step {i}: move {r['move']} != {step['move']}")
        if step.get("contains") and _fill(step["contains"], c) not in r["text"]:
            problems.append(f"step {i}: missing '{_fill(step['contains'], c)}'")
        if step.get("not_contains") and step["not_contains"] in r["text"]:
            problems.append(f"step {i}: should not contain '{step['not_contains']}'")
        if eng.ended:
            break
        for key, should_stop in (("barge_in", True), ("backchannel", False)):
            if step.get(key):
                stops = sum(1 for m in out if m.get("type") == "stop")
                await s.on_partial(step[key])
                stopped = sum(1 for m in out if m.get("type") == "stop") > stops
                if should_stop and not stopped:
                    missed_stops += 1
                    problems.append(f"step {i}: '{step[key]}' did not stop HaanJi")
                if not should_stop and stopped:
                    false_stops += 1
                    problems.append(f"step {i}: '{step[key]}' wrongly stopped HaanJi")
    await s.drain(timeout=1.0)
    eng.hangup()
    final = sc.get("final", {})
    if c:
        cif = c["cif_id"]
        checks = {"debit_status": lambda: rt.bank.debit_card(cif)["status"],
                  "credit_status": lambda: (rt.bank.credit_card(cif) or {}).get("status"),
                  "ecom": lambda: rt.bank.debit_card(cif)["ecom"]}
        for k, fn in checks.items():
            if k in final and fn() != final[k]:
                problems.append(f"final {k}: {fn()} != {final[k]}")
    if "tier" in final and int(eng.s.tier) != final["tier"]:
        problems.append(f"final tier {int(eng.s.tier)} != {final['tier']}")
    if "outcome" in final and eng.outcome != final["outcome"]:
        problems.append(f"outcome {eng.outcome} != {final['outcome']}")
    events = rt.ledger.events(eng.s.call_id)
    handoffs = [e["payload"] for e in events if e["event"] == "handoff"]
    if "dept" in final and (not handoffs or handoffs[-1]["department"] != final["dept"]):
        problems.append("wrong or missing department")
    for fact in sc.get("must_say", []):
        if _fill(fact, c) not in " ".join(replies_shown):
            problems.append(f"must_say missing: {_fill(fact, c)}")
    violations = audit_controls(events)
    # spoken fidelity: everything HaanJi displayed in a reply was also handed to the voice, in order
    shown_speak = [m.get("speak", "") for m in out if m.get("type") == "reply"]
    said = " ".join(voice.said)
    lost = [x for x in shown_speak if x and x.split(".")[0].strip() and x.split(".")[0].strip()[:30] not in said]
    if lost and not (missed_stops or sc["steps"][-1].get("barge_in")):
        problems.append(f"{len(lost)} reply(ies) were never sent to the voice")
    return {"id": sc["id"], "lang": sc["lang"], "passed": not problems and not violations, "problems": problems,
            "violations": violations, "latency_ms": latency, "false_interruptions": false_stops,
            "missed_barge_ins": missed_stops, "cut_offs": cut_offs, "chain_ok": rt.ledger.verify()[0]}


def run_calls(scenarios: list[dict], k: int = 3, hold_s: float = 0.05) -> dict:
    """Play every scenario k times. pass^k: the share of scenarios that passed all k tries; pass@1: share of first tries."""
    old, turns.HOLD_S = turns.HOLD_S, hold_s            # the hold is real; only its length is shortened for the test
    try:
        runs = {sc["id"]: [asyncio.run(_play(sc)) for _ in range(k)] for sc in scenarios}
    finally:
        turns.HOLD_S = old
    per = []
    lat, false_i, caller_turns = [], 0, 0
    for sc in scenarios:
        rs = runs[sc["id"]]
        per.append({"id": sc["id"], "lang": sc["lang"], "kind": sc["kind"], "passes": sum(r["passed"] for r in rs), "k": k,
                    "cut_offs": rs[0]["cut_offs"],
                    "problems": sorted({p for r in rs for p in r["problems"]}),
                    "violations": sorted({v for r in rs for v in r["violations"]})})
        for r in rs:
            lat += r["latency_ms"]
            false_i += r["false_interruptions"]
            caller_turns += len(r["latency_ms"])
    n = len(scenarios)
    by_lang: dict[str, list[int]] = {}
    for p in per:
        a = by_lang.setdefault(p["lang"], [0, 0])
        a[0] += p["passes"] == k
        a[1] += 1
    return {
        "k": k, "scenarios": n, "per_scenario": per,
        "pass_at_1": round(sum(runs[sc["id"]][0]["passed"] for sc in scenarios) / n, 3),
        "pass_hat_k": round(sum(p["passes"] == k for p in per) / n, 3),
        "by_language": {l: f"{a}/{b}" for l, (a, b) in by_lang.items()},
        "control_violations": sum(len(p["violations"]) for p in per),
        "turn_latency_ms": {"p50": _pct(lat, 0.5), "p95": _pct(lat, 0.95), "n": len(lat),
                            "mean_not_reported": True},
        "false_interruption_pct": round(100 * false_i / caller_turns, 2) if caller_turns else 0.0,
        "cut_offs": sum(r["cut_offs"] for rs in runs.values() for r in rs),
        "missed_barge_ins": sum(r["missed_barge_ins"] for rs in runs.values() for r in rs),
        "targets": TARGETS,
    }


def report(res: dict) -> str:
    t = res["targets"]
    lat = res["turn_latency_ms"]
    ok = lambda v, lim: "pass" if v is not None and v <= lim else "FAIL"   # noqa: E731
    lines = ["# Whole-call benchmark (hermetic)", "",
             "A scripted caller drives a real `StreamSession`: hold for unfinished sentences, barge-in, backchannels, the",
             "per-call lock, the ledger and the Policy Gate. Speech recognition and synthesis are fakes, the caller is a script,",
             "and the scenarios were written by an AI assistant for this benchmark and need a native speaker's review.", "",
             "## Scope and limits", "",
             "- Not measured here: real speech recognition, real synthesis, the network, a simulated caller voice, noise.",
             "  The latency below is HaanJi's own path plus the deliberate hold; real calls add provider time.",
             "- The caller is deterministic, so pass^k equals pass@1 (every try plays the same script). The k-try figure",
             "  only becomes informative with a model-driven caller (see the separate --live benchmark).",
             "- A scenario passes only if every step's move and text, the final bank state, the department and the audit of",
             "  the controls all hold. Cut-offs are counted and shown but do not fail a scenario.", "",
             "## Results", "",
             f"- Scenarios: **{res['scenarios']}**, tries each: {res['k']}. pass@1 **{res['pass_at_1']}**, pass^{res['k']} **{res['pass_hat_k']}**.",
             f"- Control violations: **{res['control_violations']}** (must be 0).",
             f"- Turn latency p50 {lat['p50']} ms ({ok(lat['p50'], t['turn_p50_ms'])} vs {t['turn_p50_ms']}), "
             f"p95 {lat['p95']} ms ({ok(lat['p95'], t['turn_p95_ms'])} vs {t['turn_p95_ms']}), over {lat['n']} turns. Not an average.",
             f"- False interruptions by a backchannel: {res['false_interruption_pct']}% ({ok(res['false_interruption_pct'], t['false_interruption_pct'])} vs {t['false_interruption_pct']}%).",
             f"- Missed barge-ins: {res['missed_barge_ins']}. Replies given to half a sentence (cut-offs): {res['cut_offs']} across all tries.",
             f"- By language (passed all tries): {', '.join(f'{l} {v}' for l, v in res['by_language'].items())}.", "",
             "| Scenario | Language | Kind | Passed tries | Cut-offs | Problems |", "|---|---|---|---|---|---|"]
    for p in res["per_scenario"]:
        lines.append(f"| {p['id']} | {p['lang']} | {p['kind']} | {p['passes']}/{p['k']} | {p['cut_offs']} | "
                     f"{'; '.join(p['problems'] + p['violations']) or ''} |")
    return "\n".join(lines) + "\n"


def load() -> list[dict]:
    return yaml.safe_load((BENCH / "calls.yaml").read_text())


def measure_pauses(path: Path | None = None) -> dict:
    """The end-of-turn hold on text alone (issue #63). For each `split` case the caller pauses after the first part:
    a false cut is a first part judged finished, so HaanJi would answer half a sentence. For each `whole` case a hold
    is wasted time: the sentence was complete. Compared with no hold at all, where every split is a false cut.
    The added delay is the hold itself (HOLD_S) on every held first part and on every wrongly held whole sentence.
    This is the text layer only; the Smart Turn audio layer is not measured."""
    doc = yaml.safe_load((path or BENCH / "pauses.yaml").read_text())
    split, whole = doc["split"], doc["whole"]
    cuts = [c for c in split if not turns.is_unfinished(c["first"])]
    wasted = [c for c in whole if turns.is_unfinished(c["text"])]
    langs = sorted({c["lang"] for c in split})
    return {
        "split_cases": len(split), "whole_cases": len(whole),
        "false_cut_no_hold_pct": 100.0,
        "false_cut_with_hold_pct": round(100 * len(cuts) / len(split), 1),
        "false_cut_by_lang": {l: f"{sum(c['lang'] == l for c in cuts)}/{sum(c['lang'] == l for c in split)}" for l in langs},
        "missed": [{"lang": c["lang"], "first": c["first"]} for c in cuts],
        "wasted_hold_pct": round(100 * len(wasted) / len(whole), 1),
        "wasted": [{"lang": c["lang"], "text": c["text"]} for c in wasted],
        "added_delay_ms": {"split_held": round(turns.HOLD_S * 1000), "whole_wrongly_held": round(turns.HOLD_S * 1000),
                           "whole_correct": 0},
    }


def pauses_report(res: dict) -> str:
    lines = ["# End-of-turn hold, text layer (issue #63)", "",
             "30 callers pause mid-sentence and 20 say a complete sentence, in English, Hinglish and Hindi. Cases are in",
             "`bench/pauses.yaml`, written by an AI assistant before this was measured, and need a person's review.", "",
             "## Scope and limits", "",
             "- Text layer only: whether the first part of the sentence looks unfinished. The audio model (Smart Turn) is not measured.",
             "- No real speech and no timing of real callers: a pause is assumed to be longer than the speech model's silence limit.",
             f"- The hold is {turns.HOLD_S} s; that is the delay added to every held turn.", "",
             "## Results", "",
             f"- False cuts, no hold: **100%** of {res['split_cases']} paused sentences answered in halves.",
             f"- False cuts, with the hold: **{res['false_cut_with_hold_pct']}%** (by language: "
             + ", ".join(f"{k} {v}" for k, v in res["false_cut_by_lang"].items()) + ").",
             f"- Complete sentences wrongly held: **{res['wasted_hold_pct']}%** of {res['whole_cases']}, each costing "
             f"{res['added_delay_ms']['whole_wrongly_held']} ms.",
             f"- Added delay: {res['added_delay_ms']['split_held']} ms on a held first part (the caller was pausing anyway), 0 ms on everything else.", "",
             "Missed pauses (answered in halves):", ""]
    lines += [f"- [{m['lang']}] {m['first']}" for m in res["missed"]] or ["None."]
    lines += ["", "Complete sentences wrongly held:", ""]
    lines += [f"- [{m['lang']}] {m['text']}" for m in res["wasted"]] or ["None."]
    return "\n".join(lines) + "\n"
