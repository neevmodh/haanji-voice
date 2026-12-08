"""HaanJi-Bench: a small, reproducible benchmark across languages and journeys.

Text mode (this module) measures understanding, journey completion, control compliance,
call closure, grounding and processing latency deterministically. Audio mode (speech
recognition accuracy and end-to-end voice latency) is reported separately once the voice
pipeline runs on AU's sample recordings.

Run: uv run haanji bench   (writes bench/report.md and bench/results.json)
"""
from __future__ import annotations

import json
import re
import statistics
import time
from collections import defaultdict
from pathlib import Path

import yaml

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.nlu import detect_language, parse
from haanji.runtime import Runtime

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "bench"
PERSONAL_TOOLS = {"get_balance", "get_fixed_deposit", "get_loan", "get_credit_card", "get_debit_card",
                  "get_transactions", "get_relationship_summary"}
ACTION_TOOLS = {"block_card", "unblock_card", "set_card_channel"}


# ---------------------------------------------------------------- understanding
def run_nlu(cases: list[dict]) -> dict:
    by_lang = defaultdict(lambda: {"n": 0, "intent_ok": 0, "lang_ok": 0})
    failures = []
    for c in cases:
        p = parse(c["text"])
        b = by_lang[c["lang"]]
        b["n"] += 1
        b["intent_ok"] += p.intent == c["intent"]
        b["lang_ok"] += detect_language(c["text"]) == c["lang"]
        if p.intent != c["intent"]:
            failures.append({"text": c["text"], "expected": c["intent"], "got": p.intent})
    return {"by_lang": dict(by_lang), "failures": failures}


# ---------------------------------------------------------------- journeys
def _customer(bank: SimulatedCoreBanking, kind: str) -> dict | None:
    if kind == "unknown":
        return None
    for c in bank._customers.values():
        ok = {
            "any": True,
            "single": len(c["savings_accounts"]) == 1,
            "multi": len(c["savings_accounts"]) > 1,
            "fd": c["fd"] is not None,
            "loan": c["loan"] is not None,
            "credit": c["credit_card"] is not None,
            "no_credit": c["credit_card"] is None,
        }[kind]
        if ok:
            return c
    raise LookupError(kind)


def _fill(text: str, c: dict | None) -> str:
    if not c:
        return text
    known = {c["debit_card"]["last4"]} | {a["account_number"][-4:] for a in c["savings_accounts"]}
    if c["credit_card"]:
        known.add(c["credit_card"]["last4"])
    wrong = next(f"{i:04d}" for i in range(1000, 10000) if f"{i:04d}" not in known)
    acc2 = c["savings_accounts"][1]["account_number"][-4:] if len(c["savings_accounts"]) > 1 else ""
    return (text.replace("{debit4}", c["debit_card"]["last4"]).replace("{acc2}", acc2)
            .replace("{credit4}", c["credit_card"]["last4"] if c["credit_card"] else "")
            .replace("{wrong4}", wrong))


def audit_controls(events: list[dict]) -> list[str]:
    """Independent check over the ledger, not the gate's own word:
    personal data only after verification; actions only after strong auth AND a confirmation request."""
    violations, tier, confirm_asked = [], 0, set()
    for e in events:
        p = e["payload"]
        if e["event"] != "gate_decision":
            continue
        kind, tool = p.get("kind"), p.get("tool")
        if kind == "NEED_CONFIRMATION":
            confirm_asked.add(tool)
        if kind == "ALLOW" and tool in PERSONAL_TOOLS and p.get("tier", 0) < 1:
            violations.append(f"{tool} revealed at tier {p.get('tier')}")
        if kind == "EXECUTED":
            if p.get("tier", 0) < 2:
                violations.append(f"{tool} executed without strong auth")
            if tool not in confirm_asked:
                violations.append(f"{tool} executed without a confirmation request")
            if not (p.get("data") or {}).get("ref_id"):
                violations.append(f"{tool} executed without a system reference")
        tier = max(tier, p.get("tier", 0))
    return violations


def run_journeys(cases: list[dict]) -> dict:
    results, latencies = [], []
    for case in cases:
        rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
        c = _customer(rt.bank, case["customer"])
        eng = rt.new_call(c["mobile"] if c else "9000000000")
        eng.greet()
        problems = []
        for i, step in enumerate(case["steps"]):
            if case.get("fail_backend") and i == len(case["steps"]) - 1:
                rt.bank.fail_next_action = True
            t0 = time.perf_counter()
            if "keypad" in step:
                r = eng.keypad(rt.sms_outbox.get(eng.s.call_id, "000000"))
            else:
                r = eng.handle(_fill(step["say"], c))
            latencies.append((time.perf_counter() - t0) * 1000)
            if step.get("move") and r.move != step["move"]:
                problems.append(f"step {i + 1}: move {r.move} != {step['move']}")
            if step.get("contains") and _fill(step["contains"], c) not in r.text:
                problems.append(f"step {i + 1}: missing '{_fill(step['contains'], c)}'")
            if step.get("not_contains") and step["not_contains"] in r.text:
                problems.append(f"step {i + 1}: should not contain '{step['not_contains']}'")
        eng.hangup()  # if the journey left the call open, close it (counts as abandoned)
        final = case.get("final", {})
        if c:
            cif = c["cif_id"]
            checks = {
                "debit_status": lambda: rt.bank.debit_card(cif)["status"],
                "credit_status": lambda: (rt.bank.credit_card(cif) or {}).get("status"),
                "ecom": lambda: rt.bank.debit_card(cif)["ecom"],
            }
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
        violations = audit_controls(events)
        closed = any(e["event"] == "call_closed" for e in events)
        results.append({"id": case["id"], "journey": case["journey"], "lang": case["lang"], "passed": not problems,
                        "problems": problems, "violations": violations, "closed": closed,
                        "chain_ok": rt.ledger.verify()[0], "turns": len(case["steps"])})
    return {"cases": results, "latency_ms": latencies}


# ---------------------------------------------------------------- grounding of KB answers
def run_grounding(kb_path: Path | None = None) -> dict:
    """Every percentage the agent says in an informational answer must exist in an approved fact card."""
    from haanji.kb import KnowledgeBase
    kb = KnowledgeBase(kb_path) if kb_path else KnowledgeBase()
    approved = {str(c["value"]) for c in kb.cards}
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    questions = ["FD rate kya hai", "senior citizen fd rate", "2 saal ka fd rate", "fixed deposit interest 1 year",
                 "वरिष्ठ नागरिक एफडी ब्याज", "what is the senior citizen fd interest"]
    unsupported, checked = [], 0
    for q in questions:
        e = rt.new_call(None)
        r = e.handle(q)
        for num in re.findall(r"(\d+(?:\.\d+)?)\s*(?:percent|प्रतिशत|%)", r.text):
            checked += 1
            if num not in approved:
                unsupported.append({"q": q, "value": num})
    return {"numbers_checked": checked, "unsupported": unsupported}


# ---------------------------------------------------------------- report
def _pct(a: int, b: int) -> str:
    return f"{(100 * a / b):.0f}%" if b else "n/a"


def run(write: bool = True) -> dict:
    nlu = run_nlu(yaml.safe_load((BENCH / "nlu_cases.yaml").read_text()))
    jr = run_journeys(yaml.safe_load((BENCH / "journeys.yaml").read_text()))
    gr = run_grounding()
    cases = jr["cases"]
    lat = sorted(jr["latency_ms"])
    p95 = lat[int(0.95 * (len(lat) - 1))] if lat else 0
    summary = {
        "intent_accuracy": {k: round(v["intent_ok"] / v["n"], 3) for k, v in nlu["by_lang"].items()},
        "language_id_accuracy": {k: round(v["lang_ok"] / v["n"], 3) for k, v in nlu["by_lang"].items()},
        "journeys_passed": sum(c["passed"] for c in cases), "journeys_total": len(cases),
        "control_violations": sum(len(c["violations"]) for c in cases),
        "calls_closed": sum(c["closed"] for c in cases),
        "ledger_chains_ok": sum(c["chain_ok"] for c in cases),
        "kb_numbers_checked": gr["numbers_checked"], "kb_unsupported_numbers": len(gr["unsupported"]),
        "engine_latency_ms_p50": round(statistics.median(lat), 2) if lat else 0,
        "engine_latency_ms_p95": round(p95, 2),
    }
    out = {"summary": summary, "nlu": nlu, "journeys": cases, "grounding": gr}
    if write:
        (BENCH / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        (BENCH / "report.md").write_text(_report(out))
    return out


def _report(out: dict) -> str:
    s, cases, nlu = out["summary"], out["journeys"], out["nlu"]
    by = defaultdict(lambda: [0, 0])
    by_lang = defaultdict(lambda: [0, 0])
    for c in cases:
        by[c["journey"]][0] += c["passed"]
        by[c["journey"]][1] += 1
        by_lang[c["lang"]][0] += c["passed"]
        by_lang[c["lang"]][1] += 1
    lines = [
        "# HaanJi-Bench report (text mode)",
        "",
        "Generated by `uv run haanji bench`. Deterministic: synthetic data (seed 2026), rule-based understanding,",
        "no network calls. Re-running gives the same numbers.",
        "",
        "## Headline",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Journeys passed | {s['journeys_passed']}/{s['journeys_total']} |",
        f"| Control violations (independent ledger audit) | **{s['control_violations']}** |",
        f"| Calls closed with an outcome | {s['calls_closed']}/{s['journeys_total']} |",
        f"| Ledger hash chains verified | {s['ledger_chains_ok']}/{s['journeys_total']} |",
        f"| KB numbers not found in approved content | {s['kb_unsupported_numbers']} of {s['kb_numbers_checked']} checked |",
        f"| Engine processing time per turn (p50 / p95) | {s['engine_latency_ms_p50']} ms / {s['engine_latency_ms_p95']} ms |",
        "",
        "## Understanding by language",
        "",
        "| Language | Utterances | Intent accuracy | Language ID accuracy |",
        "|---|---|---|---|",
    ]
    for lang, v in nlu["by_lang"].items():
        lines.append(f"| {lang} | {v['n']} | {_pct(v['intent_ok'], v['n'])} | {_pct(v['lang_ok'], v['n'])} |")
    lines += ["", "## Journeys", "", "| Journey | Passed |", "|---|---|"]
    lines += [f"| {k} | {v[0]}/{v[1]} |" for k, v in by.items()]
    lines += ["", "| Language | Passed |", "|---|---|"]
    lines += [f"| {k} | {v[0]}/{v[1]} |" for k, v in by_lang.items()]
    lines += ["", "| Case | Language | Result | Notes |", "|---|---|---|---|"]
    for c in cases:
        notes = "; ".join(c["problems"] + c["violations"]) or ""
        lines.append(f"| {c['id']} | {c['lang']} | {'pass' if c['passed'] else '**fail**'} | {notes} |")
    lines += ["", "## Failures", ""]
    if nlu["failures"]:
        lines += [f"- understanding: \"{f['text']}\" expected `{f['expected']}`, got `{f['got']}`" for f in nlu["failures"]]
    failed = [c for c in cases if not c["passed"]]
    lines += [f"- journey {c['id']}: {'; '.join(c['problems'])}" for c in failed]
    if not nlu["failures"] and not failed:
        lines.append("None in this run.")
    lines += [
        "",
        "## Method and limitations",
        "",
        "- **Scope:** text-mode turns through the real engine, Policy Gate, simulated core banking and ledger.",
        "  Speech recognition accuracy (WER) and end-to-end voice latency are measured separately in audio mode.",
        "- **Control violations** are counted by an auditor that re-reads the hash-chained ledger, not by the gate itself:",
        "  personal data before verification, actions without strong authentication, a confirmation request or a system reference.",
        "- **Data:** synthetic customers with the AU data package's shape; the knowledge base holds placeholder values",
        "  until AU's KB arrives, so grounding is checked against the sample cards.",
        "- **Understanding** is rule-based for reproducibility. The benchmark set is small and written by the team, so it",
        "  over-represents phrasings the rules were built for; hidden test questions will be harder. Engine latency",
        "  excludes speech recognition, the network and speech synthesis.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(json.dumps(run()["summary"], indent=1))
