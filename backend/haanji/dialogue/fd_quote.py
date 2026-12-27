"""What a new fixed deposit would grow to: read from the sentence, computed by code from an approved rate card.

Nothing here needs the caller's identity, because it is not about a deposit they hold. Only 1, 2 and 3 years are
quoted, below one crore: those are the tenures and amounts whose rate is on a card of its own.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

_FD = re.compile(r"\bfds?\b|fixed deposit|एफ ?डी|मुदत ठेव|फिक्स्ड डिपॉजिट|એફ ?ડી|ફિક્સ્ડ ડિપોઝિટ")
_GROW = re.compile(r"\b(milega|milenge|milegi|get|receive|grow|become|banega|banenge|maturity)\b|मिलेगा|मिलेंगे|मिळ|મળશે")
# "3 lakh for 2 years, how much will I get back": money put away for a time, though nobody said "deposit"
_PUT = re.compile(r"\b(rakh\w*|daal\w*|dal\w*|jama|put|keep|deposit|invest|get back|lagau\w*)\b|रख|डाल|जमा|ठेव|રાખ|મૂક|જમા")
_NOT_PUT = re.compile(r"\b(loans?|emi|borrow|sip|mutual|insurance|salary)\b|लोन|कर्ज|ईएमआई|લોન")
# "Teen lakh ka do saal mein kitna?": a sum, a time and "how much" are enough, unless it is money borrowed, spent or wanted
_HOW_MUCH = re.compile(r"\b(kitn[aei]|how much|what)\b|कितन|किती|કેટલ", re.I)
_OTHER_SUM = re.compile(r"\b(chahiye|need|want|spen[dt]\w*|kharch\w*|paid|transactions?|statement|balance|gay[aei]|gaya|kist|instal?ments?|tax|charges?|fees?|insurance|cover|bima|policy)\b|"
                        r"चाहिए|खर्च|बैलेंस|किस्त|किश्त|हप्त|गया|गए|हवे|पाहिजे|शिल्लक|बीमा|विमा|જોઈએ|ખર્ચ|બેલેન્સ|હપ્ત|વીમ|कर्ज|ऋण", re.I)
# a deposit the caller already has is their own data, and stays behind verification
_HELD = re.compile(r"\b(my|mera|meri|mere|i have|matures?|matured|existing)\b|मेर[ाीे]|माझ|માર[ાીોુ]")
# "mera naam Neha hai, FD 2 lakh ki...": their name, not their deposit
_NAME = re.compile(r"\b(mera|my) (naam|name)( is)? \w+( hai)?\b|मेरा नाम \S+( है)?|माझे नाव \S+( आहे)?|મારું નામ \S+( છે)?")
_YEARS = {"1": 1, "one": 1, "a": 1, "ek": 1, "एक": 1, "એક": 1, "2": 2, "two": 2, "do": 2, "दो": 2, "दोन": 2, "બે": 2,
          "3": 3, "three": 3, "teen": 3, "तीन": 3, "ત્રણ": 3}
_TENURE = re.compile(r"([\w.\u0900-\u0AFF]+)[\s-]*(years?|yrs?|saal|sal|साल|वर्षे|वर्षां|वर्ष|વર્ષ)")
_OTHER_TENURE = re.compile(r"\b(months?|mahin\w*|days?|din)\b|महीन|दिन|महिन|મહિન|દિવસ")
_SCALE = {"k": 1_000, "thousand": 1_000, "hazaar": 1_000, "hazar": 1_000, "हजार": 1_000, "हज़ार": 1_000, "હજાર": 1_000,
          "lakh": 100_000, "lac": 100_000, "lakhs": 100_000, "लाख": 100_000, "લાખ": 100_000,
          "crore": 10_000_000, "crores": 10_000_000, "करोड़": 10_000_000, "कोटी": 10_000_000, "કરોડ": 10_000_000}
# Marathi and Gujarati join the case ending to the scale word: "लाखाची", "લાખની"
_DIGITS = re.compile(rf"(\d[\d,]*(?:\.\d+)?)\s*(?:({'|'.join(sorted(_SCALE, key=len, reverse=True))})[\u0900-\u0AFF]*)?(?![\w\u0900-\u0AFF])")
# number words as callers say them, before lakh, hazaar or crore
UNITS: dict[str, float] = {w: v for words, v in (
    ("ek one एक એક", 1), ("do two दो दोन બે", 2), ("teen tin three तीन ત્રણ", 3), ("chaar char four चार ચાર", 4), ("paanch panch five पाँच पांच पाच પાંચ", 5),
    ("chhe chhah che six छह छः छे सहा છ", 6), ("saat sat seven सात સાત", 7), ("aath eight आठ આઠ", 8), ("nau nine नौ नऊ નવ", 9), ("das dus ten दस दहा દસ", 10),
    ("gyarah eleven ग्यारह अकरा અગિયાર", 11), ("barah baarah twelve बारह बारा બાર", 12), ("pandrah fifteen पंद्रह पन्द्रह पंधरा પંદર", 15), ("bees twenty बीस वीस વીસ", 20),
    ("pachees pachis पच्चीस पंचवीस પચ્ચીસ", 25), ("tees thirty तीस ત્રીસ", 30), ("paintees पैंतीस पस्तीस પાંત્રીસ", 35), ("chalis chaalees forty चालीस चाळीस ચાલીસ", 40),
    ("pachaas pachas fifty पचास पन्नास પચાસ", 50), ("saath sixty साठ સાઠ", 60), ("sattar seventy सत्तर સિત્તેર", 70), ("assi eighty अस्सी ऐंशी એંસી", 80),
    ("nabbe ninety नब्बे नव्वद નેવું", 90), ("dedh डेढ़ डेढ दीड દોઢ", 1.5), ("dhai dhaai ढाई अडीच અઢી", 2.5)) for w in words.split()}
_WORD_AMOUNT = re.compile(rf"(?:(sadhe|saadhe|साढ़े|साडे|સાડા)\s+)?([a-z\u0900-\u0AFF.]+)\s+({'|'.join(sorted(_SCALE, key=len, reverse=True))})[\u0900-\u0AFF]*(?![a-z])")
_JOINED = re.compile(r"\s*(?:and|aur|और|आणि|અને)?\s*")
_MONTHS = re.compile(r"(\d{1,2}|[a-z\u0900-\u0AFF]+)[\s-]*(?:months?|mahin\w*|महीन|महिन|મહિન)")
_TEENS = {"atharah": 18, "athara": 18, "eighteen": 18, "अठारह": 18, "अठरा": 18, "અઢાર": 18}
_SENIOR = re.compile(r"senior|वरिष्ठ|सीनियर|सिनियर|બુઝુર્ગ|સિનિયર|સીનિયર|buzurg")
MIN_AMOUNT, MAX_AMOUNT = 1_000, 10_000_000


def amount_in(text: str) -> int | None:
    """The largest rupee amount in the sentence, in digits ("50,000", "2.5 lakh") or in words ("pachaas hazaar")."""
    t = text.lower()
    found, end, last = [], None, None
    for m in _DIGITS.finditer(t):
        value, scale = Decimal(m[1].replace(",", "")) * _SCALE.get(m[2], 1), _SCALE.get(m[2])
        if last and scale and scale < last and _JOINED.fullmatch(t[end:m.start()]):
            found[-1] += value                   # "12 lakh 50 thousand" is one sum, not the larger of two
        else:
            found.append(value)
        end, last = m.end(), scale
    found = [n for n in found if n >= MIN_AMOUNT]
    if found:
        return int(max(found))
    total, last = Decimal(0), None
    for half, word, scale in _WORD_AMOUNT.findall(t):
        if word not in UNITS:
            continue                             # "kuch lakh": how many was not said, so it is asked, never guessed
        if last is not None and _SCALE[scale] >= last:
            break                                # "ek lakh ... do lakh": two amounts, not one sum
        total, last = total + (Decimal(str(UNITS[word])) + (Decimal("0.5") if half else 0)) * _SCALE[scale], _SCALE[scale]
    return int(total) if total >= MIN_AMOUNT else None


def years_in(text: str) -> int | None:
    """1, 2 or 3 when the sentence names exactly that tenure; 0 for a tenure that has no card; None for none."""
    t = text.lower()
    m = _TENURE.search(t)
    if m:
        return 0 if _OTHER_TENURE.search(t) else _YEARS.get(m.group(1), 0)
    return 0 if _OTHER_TENURE.search(t) else None


def months_in(text: str) -> int | None:
    """18 for "18 mahine ke liye"; None when no number of months, or a number of years as well, is named."""
    t = text.lower()
    m = _MONTHS.search(t)
    if not m or _TENURE.search(t):
        return None
    n = int(m[1]) if m[1].isdigit() else _TEENS.get(m[1], UNITS.get(m[1]))
    return int(n) if n and n == int(n) else None


def month_card(kb, months: int, senior: bool) -> tuple[Decimal, dict] | None:
    """The approved rate for a number of months: the card of that many years, or the bands card when it covers them."""
    if months in (12, 24, 36):
        return rate_card(kb, months // 12, senior)
    card = next((c for c in kb.cards if c["id"] == "fd_rate_other_bands"), None)
    if not card or not any(a <= months <= b for a, b in card.get("tenure_bands") or ()):
        return None
    rate = card["value"].get("senior" if senior else "rate")
    return (Decimal(str(rate)), card) if rate else None


def asked(text: str, about_deposits: bool, about_loans: bool = False) -> bool:
    """A question about money the caller might put in, not about a deposit they hold."""
    t = _NAME.sub(" ", text.lower())
    if not about_loans and _HOW_MUCH.search(t) and years_in(t) and not (_HELD.search(t) or _NOT_PUT.search(t) or _OTHER_SUM.search(t)) and amount_in(t):
        return True
    return bool(_GROW.search(t) and not _HELD.search(t) and (
        _FD.search(t) or about_deposits or (_PUT.search(t) and not _NOT_PUT.search(t) and years_in(t) is not None)) and amount_in(t))


def senior_in(text: str) -> bool:
    return bool(_SENIOR.search(text.lower()))


def rate_card(kb, years: int, senior: bool) -> tuple[Decimal, dict] | None:
    """The approved rate for exactly this tenure and its card, or None when no card states it."""
    cards = {c["id"]: c for c in kb.cards}
    general, own = cards.get(f"fd_rate_general_{years}y"), cards.get(f"fd_rate_senior_{years}y")
    for card, keys in ((own, ("exact", "rate")), (general, ("senior",))) if senior else ((general, ("exact", "rate")),):
        value = card.get("value") if card else None
        if isinstance(value, dict):
            value = next((value[k] for k in keys if k in value), None)
        elif keys == ("senior",):
            value = None                       # a card with one plain rate states the general rate only
        if value is not None:
            return Decimal(str(value)), card
    return None


def estimate(amount: int, rate: Decimal, years: float) -> Decimal:
    """Quarterly compounding, as in `calc.fd_maturity_estimate`. 18 months are 1.5 years."""
    grown = Decimal(amount) * (Decimal(1) + rate / Decimal(400)) ** (Decimal(str(years)) * 4)
    return grown.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
