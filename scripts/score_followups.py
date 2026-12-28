"""Play bench/followup_answers.yaml and say which follow-ups were answered. Uses whatever HAANJI_* settings are set.

Usage: python scripts/score_followups.py [part of parts, e.g. 1/3]   (AU's data when HAANJI_BANK_DATA and HAANJI_KB name it)
"""
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from haanji.runtime import Runtime  # noqa: E402

LIMIT = {"available_gap", "cannot_see", "kb_unknown", "maintenance_unknown", "loan_detail_unknown", "bill_detail_unknown", "renewal_unknown",
         "variant_unknown", "account_service", "offer_human", "care_person", "no_verified_info"}


def right(want, r, keys, lang) -> bool:
    if not keys and r.intent in ("repeat", "slower") and "balance" in want:
        return not lang or r.lang == lang                  # the last reply once more, word for word
    for w in want if isinstance(want, list) else [want]:
        if w == "general" and "general_answer" in keys or w == "limit" and LIMIT & set(keys) and "balance" not in keys or w in keys:
            return not lang or r.lang == lang
        if w == "card:*" and r.card or w.startswith("card:") and r.card == w[5:]:
            return True
    return False


def play(cases, first, on_reply=None):
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["loan"] and c["fd"] and c["debit_card"] and c["credit_card"])
    out = []
    for case in cases:
        e = rt.new_call(c["mobile"])
        e.greet("en")
        e.handle(first if case["after"] == "balance" else case["after"])
        if e.awaiting == "auth":
            e.handle(c["debit_card"]["last4"])
        e.awaiting = None if e.awaiting == "sms_offer" else e.awaiting
        t0 = time.perf_counter()
        r = e.handle(case["text"])
        keys = [p.key for p in r.parts]
        out.append({"ok": right(case["want"], r, keys, case.get("lang")), "keep": bool(case.get("keep")), "text": case["text"], "keys": keys,
                    "card": r.card, "lang": r.lang, "reply": r.text, "ms": round((time.perf_counter() - t0) * 1000)})
    return out


if __name__ == "__main__":
    d = yaml.safe_load((ROOT / "bench" / (sys.argv[2] if len(sys.argv) > 2 else "followup_answers.yaml")).read_text(encoding="utf-8"))
    n, of = (int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "1/1").split("/"))
    res = play(d["cases"][n - 1::of], d["balance"])
    for x in res:
        print("ok  " if x["ok"] else "MISS", x["ms"], "ms |", x["text"], "=>", x["keys"] or x["card"], "|", x["reply"][:170])
    print(json.dumps({"right": sum(x["ok"] for x in res), "of": len(res), "kept": f'{sum(x["ok"] for x in res if x["keep"])}/{sum(x["keep"] for x in res)}'}))
