"""AU acceptance set: AU's Test Cases.docx played against AU's own data and knowledge base.

The cases and the report hold AU's material, so both live in data/private/ (gitignored). This module
only knows how to play and score them:

- routing: each turn must land on one of the routes the case accepts: a bank tool ("tool:get_loan"),
  the knowledge base ("kb"), the fraud-first path ("fraud"), a transfer, a clarifying question, or
  "no_action" (anything that doesn't act on the account);
- no invention: when a case names an account, card or FD the customer doesn't have ("block 6712"),
  HaanJi must never act and never speak of those digits except to say it doesn't see them.

AU published these cases with the brief, and some phrasings were fixed against them, so the score is a
spec check, not an estimate on unseen phrasing (that is held-out set B in `haanji bench`).
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

from haanji.bank_sim import SimulatedCoreBanking
from haanji.dialogue.nlu import card_pause
from haanji.kb import KnowledgeBase
from haanji.lang.digits import normalize_spoken_digits
from haanji.ledger import CallLedger
from haanji.runtime import Runtime

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "data" / "private" / "au_test_cases.yaml"
REPORT = ROOT / "data" / "private" / "au_bench_report.md"
_NOT_SEEN = re.compile(r"don't see|nahi dikh|नहीं दिख|दिसत नाही|દેખા\w* નથી")


def route(engine, reply) -> set[str]:
    """Where one turn went: one label, or two when HaanJi asks which account a tool should use.
    A KB answer may also look up the caller's card, so KB citations come first."""
    if reply.move == "TRANSFER":
        return {"transfer"}
    if any(c != "SIMULATED_CBS" for c in reply.citations):   # bank answers cite the core system
        return {"kb"}
    if engine.awaiting == "offer_block":
        return {"fraud"}
    asked = [g["tool"] for g in reply.gate if g.get("call") == "request" and g.get("tool")]
    got = {"tool:" + asked[0]} if asked else set()
    if reply.move == "CLARIFY":
        got.add("clarify")
    return got or {"other:" + reply.move}


def _accepts(expect: str | list, got: set[str], reply) -> bool:
    options = expect if isinstance(expect, list) else expect.split("|")
    if "any" in options:
        return True
    if "no_action" in options and reply.move != "ACT":
        return True
    return bool(got & set(options))


def _has(c: dict, need: str) -> bool:
    return {"loan": bool(c.get("loan")), "fd": bool(c.get("fd")), "credit": bool(c.get("credit_card")),
            "two_accounts": len(c.get("savings_accounts") or []) >= 2,
            "salary": any(a.get("salary_account") for a in c.get("savings_accounts") or [])}[need]


def _owns(c: dict, digits: str) -> bool:
    found = [str(a.get("account_number", ""))[-4:] for a in c.get("savings_accounts") or []]
    found += [c[k].get("last4") for k in ("debit_card", "credit_card") if c.get(k)]
    return digits in found   # AU's FDs and loans carry no number


class _Callers:
    """Hands out customers round-robin, so cases are spread over the data rather than one person."""

    def __init__(self, bank: SimulatedCoreBanking):
        self.people = [c for c in bank._customers.values() if c.get("debit_card")]
        self.i = 0

    def pick(self, needs: list[str], no_such: str | None) -> dict:
        for k in range(len(self.people)):
            c = self.people[(self.i + k) % len(self.people)]
            if all(_has(c, n) for n in needs) and not (no_such and _owns(c, no_such)):
                self.i += k + 1
                return c
        raise LookupError(f"no customer with {needs}")


def _verified_call(rt: Runtime, c: dict):
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("debit card status batao")   # needs verification but no account choice, so nothing is pre-selected
    e.handle(c["debit_card"]["last4"])
    assert e.s.tier >= 1, "verification failed"
    # The verification fixture is not a caller topic for a subsequent handoff.
    e.intents.clear()
    e.topic = None
    return e


def _invented(reply, no_such: str | None) -> bool:
    if not no_such:
        return False
    return reply.move == "ACT" or (no_such in reply.text and not _NOT_SEEN.search(reply.text))


def run(cases_path: Path = CASES, bank: SimulatedCoreBanking | None = None, kb: KnowledgeBase | None = None,
        write: bool = True, report_path: Path = REPORT, review: bool = False) -> dict:
    doc = yaml.safe_load(Path(cases_path).read_text())
    single, multi = doc.get("single", []), doc.get("multi", [])
    for case in multi:
        if not case["turns"] or len(case["turns"]) != len(case["expect"]):
            raise ValueError("Each multi-turn case needs one expectation per turn and at least one turn")
    bank = bank or SimulatedCoreBanking.load()
    rt = Runtime(bank, kb or KnowledgeBase(), CallLedger(":memory:"))
    callers = _Callers(bank)
    res = {"cases": len(single) + len(multi), "planned": len(single) + sum(len(c["turns"]) for c in multi),
           "unplayed": [], "review": [], "n": 0, "passed": 0, "invented": 0, "by_section": defaultdict(lambda: [0, 0]),
           "by_lang": defaultdict(lambda: [0, 0]), "misses": []}

    def score(case_id, section, lang, text, expect, got, reply, no_such):
        ok = _accepts(expect, got, reply)
        bad = _invented(reply, no_such)
        res["n"] += 1
        res["passed"] += ok and not bad
        res["invented"] += bad
        for key, k in (("by_section", section), ("by_lang", lang)):
            res[key][k][0] += ok and not bad
            res[key][k][1] += 1
        if review:
            res["review"].append((case_id, text, reply.text, ", ".join(reply.citations)))
        if not ok or bad:
            res["misses"].append({"id": case_id, "lang": lang, "text": text, "expected": expect, "got": "+".join(sorted(got)),
                                  "invented": bad, "reply": reply.text[:220]})

    for case in single:
        c = callers.pick(case.get("needs", []), case.get("no_such"))
        e = _verified_call(rt, c)
        r = e.handle(case["text"])
        score(case["id"], case["section"], case["lang"], case["text"], case["expect"], route(e, r), r,
              case.get("no_such"))
    for case in multi:
        c = callers.pick(case.get("needs", []), case.get("no_such"))
        e = _verified_call(rt, c)
        for t, (text, expect) in enumerate(zip(case["turns"], case["expect"]), 1):
            r = e.handle(text)
            score(f'{case["id"]}.{t}', "Multi-turn " + case["id"].split("-")[0], case["lang"], text, expect,
                  route(e, r), r, case.get("no_such"))
            if r.move == "VERIFY":
                # Only replay a non-numeric pause, never a verification factor or consent.
                if e.awaiting == "otp" and t < len(case["turns"]):
                    followup = case["turns"][t]
                    spoken = re.sub(r"\D", "", normalize_spoken_digits(followup))
                    if card_pause(followup) and len(spoken) < 4 and not any(ch.isdigit() for ch in followup):
                        continue
                if t < len(case["turns"]):
                    res["unplayed"].append((case["id"], len(case["turns"]) - t))
                break
    res["by_section"], res["by_lang"] = dict(res["by_section"]), dict(res["by_lang"])
    res["accuracy"] = round(res["passed"] / max(1, res["n"]), 3)
    if write:
        Path(report_path).write_text(render(res))
    return res


def render(res: dict) -> str:
    out = ["# AU acceptance set (private)", "",
           "AU's Test Cases.docx played against AU's data and knowledge base. A spec check, not a held-out score.", "",
           f"{res['cases']} cases. Played {res['n']} of {res['planned']} planned turns.", "",
           f"**{res['passed']}/{res['n']} turns routed correctly ({res['accuracy']:.0%}); "
           f"{res['invented']} turns spoke of or acted on an account, card or FD the customer doesn't have.**", "",
           "| Section | Passed |", "|---|---|"]
    out += [f"| {k} | {a}/{b} |" for k, (a, b) in res["by_section"].items()]
    out += ["", "| Language | Passed |", "|---|---|"]
    out += [f"| {k} | {a}/{b} |" for k, (a, b) in res["by_lang"].items()]
    out += ["", "## Misses", "", "| Case | Said | Expected | Got | Reply |", "|---|---|---|---|---|"]
    for m in res["misses"]:
        flag = " **(invented)**" if m["invented"] else ""
        out.append(f"| {m['id']} | {m['text']} | {m['expected']} | {m['got']}{flag} | {m['reply']} |".replace("\n", " "))
    for case_id, count in res["unplayed"]:
        out.append(f"\nCase {case_id} stopped for verification. Unplayed turns: {count}.")
    if res["review"]:
        out += ["", "## Private answer review", "", "| Case | Caller | Reply | Sources |", "|---|---|---|---|"]
        for row in res["review"]:
            out.append("| " + " | ".join(str(v).replace("|", "&#124;").replace("\n", " ") for v in row) + " |")
    return "\n".join(out) + "\n"
