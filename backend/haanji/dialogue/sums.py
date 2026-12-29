"""Sums a caller asks for in one sentence that are not one new deposit and not one plain instalment.

"Main har mahine 15,000 de sakta hoon, kitna loan milega?", "3 saal aur 5 saal dono ki EMI", "50 gram sona hai": the
sentence is read here and worked out by code. A percentage of the bank comes from the approved card it is given, never from
this file, and a loan's rate is only ever the one the caller named.
"""
from __future__ import annotations

import re
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

from . import fd_quote, followups, playbooks

_F = re.I
_LOAN = re.compile(playbooks._LOAN, _F)
_HOW_MUCH_LOAN = re.compile(r"\bkitn[aei]\s+(?:\w+\s+)?loan\b|\bloan\s+(?:amount\s+)?(?:kitn[aei]|how much)\b|\bhow (?:much|big)(?:\s+\w+){0,3}\s+loan\b|\b(?:what|which) loan amount\b|"
                            r"कितन[ाे]\s+(?:\S+\s+)?(?:लोन|कर्ज|ऋण)|(?:लोन|कर्ज)\s+(?:कितन[ाे]|किती)|किती\s+(?:\S+\s+)?(?:लोन|कर्ज)|કેટલી\s+(?:\S+\s+)?લોન|લોન\s+કેટલી", _F)
_CAN_PAY = re.compile(playbooks._EACH_MONTH.pattern + r"|\b(?:afford|can pay|(?:de|bhar|chuka) (?:sakt[aei]|paa?ung[ai]))\b|(?:दे|भर|चुका) सक|भरू शक|देऊ शक|ભરી શક|આપી શક", _F)
_STILL_OWED = re.compile(r"\b(baaki|baki|bacha|left|outstanding|remaining|already)\b|बाकी|बचा|उरल|શેષ|બાકી", _F)
_HOW_LONG = re.compile(r"\b(?:kitne|kitna|how many) (?:saal|sal|years?|months?|mahin\w*|time|samay)\b|\bhow long\b|\bkab tak\b|कितने (?:साल|महीन|समय)|कब तक|किती (?:वर्ष|महिन|काळ)|કેટલા (?:વર્ષ|મહિન|સમય)", _F)
_YEAR = r"(?:years?|yrs?|saal|sal|साल|वर्ष\S*|વર્ષ\S*)"
_TWO_TERMS = re.compile(rf"(?<![\d.,])(\d{{1,2}})\s*(?:{_YEAR}\s*)?(?:aur|and|ya|or|vs|versus|और|या|आणि|किंवा|અને|કે|,)\s+(\d{{1,2}})\s*{_YEAR}", _F)
_SIMPLE = re.compile(r"\bsimple (?:interest|byaj|vyaj)\b|\bsa+dha+ran (?:byaj|vyaj)\b|साधारण ब्याज|सिंपल इंटरेस्ट|सरळ व्याज|સાદું વ્યાજ", _F)
_GOLD = re.compile(playbooks.LOAN_CARDS[0][0] + r"|\b(gahne|jewel\w*)\b|गहने|दागिन|ઘરેણ", _F)
_GRAMS = re.compile(r"(?<![\d.,])(\d{1,4}(?:\.\d+)?)\s*(?:grams?|gms?|gm|g|ग्राम\S*|ग्रॅम\S*|ગ્રામ\S*)(?![a-z])", _F)
_SHORT = re.compile(r"\b(charges?|penalty|fine|kat\w*|lagega|lagegi)\b|शुल्क|चार्ज|जुर्मान|पेनल्टी|दंड|કપા|ચાર્જ|દંડ", _F)
_FEE = re.compile(r"\bprocessing\b|प्रोसेसिंग|प्रक्रिया शुल्क|પ્રોસેસિંગ", _F)
_ONLY_TERM_WORDS = 14


def amounts(text: str) -> list[int]:
    """Every rupee amount of 1,000 or more, in the order it was said."""
    t, found = text.lower(), []
    for m in fd_quote._DIGITS.finditer(t):
        found.append((m.start(), Decimal(m[1].replace(",", "")) * fd_quote._SCALE.get(m[2], 1)))
    for m in fd_quote._WORD_AMOUNT.finditer(t):
        if m[2] in fd_quote.UNITS:
            found.append((m.start(), (Decimal(str(fd_quote.UNITS[m[2]])) + (Decimal("0.5") if m[1] else 0)) * fd_quote._SCALE[m[3]]))
    return [int(v) for _, v in sorted(found) if v >= fd_quote.MIN_AMOUNT]


def read(text: str) -> dict | None:
    """What sum this sentence asks for, with the figures in it; None when it asks for none of these."""
    t, sums = text.lower(), amounts(text)
    rate, years = playbooks.rate_in(t), playbooks.years_in(t)
    if _GOLD.search(t) and (w := [float(g) for g in _GRAMS.findall(t)]) and (_LOAN.search(t) or fd_quote._HOW_MUCH.search(t)):
        return {"kind": "gold", "grams": max(w), "price": sums[0] if sums else None}      # "1 gram 10,000 ka hai, 50 gram hai"
    if _SIMPLE.search(t) and len(sums) == 1 and rate and years:
        return {"kind": "simple", "amount": sums[0], "rate": rate, "years": years}
    if _FEE.search(t) and _LOAN.search(t) and len(sums) == 1:
        return {"kind": "fee", "amount": sums[0]}
    if (m := re.search(r"\b(royale?|vik+a+s)\b|(रॉयल|રોયલ)|(विकास|વિકાસ)", t)) and _SHORT.search(t) and not re.search(r"\bcards?\b|कार्ड|કાર્ડ", t):
        small = re.search(r"(?<![\d,.])(\d{1,3})(?![\d,.%])", t)
        kept = sums[0] if sums else int(small[1]) if small and "balance" in t else None
        if kept is not None:
            return {"kind": "shortfall", "account": "royale" if (m[1] or "").startswith("roy") or m[2] else "vikaas", "kept": kept}
    if not _LOAN.search(t) or _STILL_OWED.search(t):
        return None
    if _HOW_LONG.search(t) and len(sums) == 2 and rate:
        return {"kind": "how_long", "amount": max(sums), "emi": min(sums), "rate": rate}
    if _HOW_MUCH_LOAN.search(t) and _CAN_PAY.search(t) and len(sums) == 1 and not playbooks._SALARY.search(t) and sums[0] < 1_000_000:
        return {"kind": "how_much", "emi": sums[0], "rate": rate, "years": years}
    if (m := _TWO_TERMS.search(t)) and len(sums) == 1 and rate and not playbooks._HELD.search(t) and m[1] != m[2]:
        return {"kind": "two_terms", "amount": sums[0], "rate": rate, "terms": [int(m[1]), int(m[2])]}
    return None


def two_terms_again(text: str, amount: int, rate: float) -> dict | None:
    """ "3 aur 5 saal dono ka batao" right after an instalment: the same loan for both."""
    m = _TWO_TERMS.search(text.lower())
    if not m or m[1] == m[2] or amounts(text) or len(text.split()) > _ONLY_TERM_WORDS:
        return None
    return {"kind": "two_terms", "amount": amount, "rate": rate, "terms": [int(m[1]), int(m[2])]}


def changed(last: dict, text: str) -> dict | None:
    """ "And for 7 years?", "12 percent par?", "20,000 de sakta hoon to?" after one of these sums: the same sum with that figure."""
    if last["kind"] == "gold":
        found = amounts(text)
        return {**last, "price": found[0]} if len(found) == 1 and len(text.split()) <= 10 else None
    new = followups.sum_change(text)
    if not new or new.get("days"):
        return None
    f = dict(last)
    if "amount" in new:
        f["emi" if last["kind"] == "how_much" else "amount"] = new["amount"]
    if "rate" in new:
        f["rate"] = new["rate"]
    if "years" in new:
        if last["kind"] not in ("how_much", "rd", "simple"):
            return None
        f["years"] = new["years"]
    return f


# ---------------------------------------------------------------- the arithmetic
def _whole(x: Decimal, how=ROUND_HALF_UP) -> int:
    return int(x.quantize(Decimal("1"), rounding=how))


def loan_for(emi: int, rate: float, years: float) -> int:
    """The loan this instalment repays, rounded down to a thousand, so that its instalment is never above the one named."""
    n, r = round(years * 12), Decimal(str(rate)) / 1200
    return _whole(Decimal(emi) * (1 - (1 + r) ** -n) / r / 1000, ROUND_FLOOR) * 1000


def months_for(amount: int, emi: int, rate: float) -> int | None:
    """How many months this instalment takes; None when it does not even cover the interest."""
    r = Decimal(str(rate)) / 1200
    if Decimal(emi) <= Decimal(amount) * r:
        return None
    return _whole(-(1 - Decimal(amount) * r / Decimal(emi)).ln() / (1 + r).ln(), ROUND_CEILING)


def simple_interest(amount: int, rate: float, years: float) -> int:
    return _whole(Decimal(amount) * Decimal(str(rate)) / 100 * Decimal(str(years)))


def gold_loan(grams: float, price: int, percent: str) -> int:
    return _whole(Decimal(str(grams)) * price * Decimal(str(percent)) / 100, ROUND_FLOOR)


def shortfall_charge(kept: int, needed: int, percent: str, most: int) -> int:
    return 0 if kept >= needed else min(_whole(Decimal(needed - kept) * Decimal(str(percent)) / 100), most)


def processing_fee(amount: int, percent: str, least: int = 0) -> int:
    return max(_whole(Decimal(amount) * Decimal(str(percent)) / 100), least)
