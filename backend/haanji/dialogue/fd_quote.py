"""What a new fixed deposit would grow to: read from the sentence, computed by code from an approved rate card.

Nothing here needs the caller's identity, because it is not about a deposit they hold. When the knowledge base carries the
bank's rate table (`meta.fd_table`), any time and amount in the table is calculated; otherwise only the tenures that have a card.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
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
# "my mother is a senior citizen": a person, not a deposit
_FAMILY = re.compile(r"\b(my|mera|meri|mere)\s+(mother|father|mom|dad|mummy|papa|parents?|wife|husband|son|daughter|grand\w+|maa|pitaji|mataji|dad[aiu]\w*|nan[aiu]\w*|bet[aei]|pati|patni|bhai|behen|sister|brother)\b|"
                     r"(मेर[ाीे]|माझ[ाीे]\S*|માર[ાીોુ]ં?)\s+(माँ|मां|माता\S*|पिता\S*|पापा|मम्मी|दादी|दादा|नानी|नाना|पत्नी|पति|बेट[ाीे]|आई|वडील|वडिलां\S*|बायको|मुलग\S*|मुली\S*|આજી|મમ્મી|પપ્પા|માતા\S*|પિતા\S*|દાદી|દાદા|પત્ની|પતિ|દીકર\S*)", re.I)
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


_ONE = {"a": 1, "an": 1, "half": 0.5, "aadha": 0.5, "aadhe": 0.5, "आधा": 0.5, "आधे": 0.5, "अर्धा": 0.5, "અડધું": 0.5,
        "sawa": 1.25, "सवा": 1.25, "सव्वा": 1.25, "સવા": 1.25}
_LENGTH = re.compile(r"(?:(sadhe|saadhe|साढ़े|साडे|સાડા)\s+)?(?<![\w\u0900-\u0AFF.,])(\d+(?:\.\d+)?|[a-z]+|[\u0900-\u0AFF]+)(\s+and\s+a\s+half\b)?[\s-]*(?:(years?|yrs?|saal|sal\b|साल|वर्ष|વર્ષ)|"
                     r"(months?|mahin|mahee?n|महीन|महिन|મહિન)|(weeks?|haft|हफ़्त|हफ्त|आठवड|અઠવાડિ)|(days?|din\b|दिन|दिवस|દિવસ))[a-z\u0900-\u0AFF]*(\s+and\s+a\s+half\b)?")
_THEN = re.compile(r"[\s,-]*(?:and|aur|और|आणि|અને)?[\s,-]*")


def _lengths(text: str) -> list[tuple[int, int, int, int]]:
    """The first length of time in the sentence, part by part: (start, end, months, days). "4 saal 6 mahine 10 din" has three."""
    parts: list[tuple[int, int, int, int]] = []
    last = 0
    for m in _LENGTH.finditer(text.lower()):
        n = float(m[2]) if m[2][0].isdigit() else UNITS.get(m[2], _ONE.get(m[2]))
        if n is None:
            continue
        unit = next(i for i in (4, 5, 6, 7) if m[i]) - 1
        if parts and (unit <= last or not _THEN.fullmatch(text[parts[-1][1]:m.start()])):
            break
        n, last = n + (0.5 if m[1] or m[3] or m[8] else 0), unit
        months, days = (round(n * 12), 0) if unit == 3 else (int(n), round((n - int(n)) * 30)) if unit == 4 else (0, round(n * (7 if unit == 5 else 1)))
        parts.append((m.start(), m.end(), months, days))
    return parts


def term_in(text: str) -> tuple[int, int] | None:
    """(months, days) for any length of time: "4 saal 6 mahine" is (54, 0), "400 days" is (0, 400). None when none is named."""
    parts = _lengths(text)
    total = sum(p[2] for p in parts), sum(p[3] for p in parts)
    return total if any(total) else None


def without_term(text: str) -> str:
    parts = _lengths(text)
    return text[:parts[0][0]] + " " + text[parts[-1][1]:] if parts else text


_DAY_ONE = date(2026, 1, 1)                      # any day in a stretch without 29 February: 365 days are 12 months


def _ends(months: int, days: int) -> date:
    y, m = divmod(_DAY_ONE.month - 1 + months, 12)
    return date(_DAY_ONE.year + y, m + 1, 1) + timedelta(days=days)


_UNIT_WORDS = {            # (one, many) for years, months, days; Marathi joins "साठी" to the last word, so that one has another form
    "en": (("year", "years"), ("month", "months"), ("day", "days")), "hinglish": (("saal",) * 2, ("mahine",) * 2, ("din",) * 2),
    "hi": (("साल",) * 2, ("महीने",) * 2, ("दिन",) * 2), "gu": (("વર્ષ",) * 2, ("મહિના",) * 2, ("દિવસ",) * 2),
    "mr": (("वर्ष", "वर्षे"), ("महिना", "महिने"), ("दिवस", "दिवस"))}
_MR_LAST = (("वर्षा", "वर्षां"), ("महिन्या", "महिन्यां"), ("दिवसा", "दिवसां"))


def term_words(months: int, days: int, lang: str) -> str:
    """ "4 years 6 months"; months alone below two years ("18 months"), as people say them."""
    y, m = divmod(months, 12) if months >= 24 or months % 12 == 0 else (0, months)
    parts = [(n, i) for i, n in enumerate((y, m, days)) if n]
    words = _UNIT_WORDS.get(lang, _UNIT_WORDS["en"])
    return " ".join(f"{n} {(_MR_LAST if lang == 'mr' and k == len(parts) - 1 else words)[i][n > 1]}" for k, (n, i) in enumerate(parts))


def sentence(months: int, days: int, lang: str) -> tuple[str, dict]:
    """The template for this length of time, and the words that name it."""
    if months and months % 12 == 0 and not days:
        return "fd_quote", {"years": months // 12}
    return ("fd_quote_months", {"months": months}) if months < 24 and months > 1 and not days else ("fd_quote_term", {"term": term_words(months, days, lang)})


def table(kb) -> dict | None:
    return (getattr(kb, "meta", None) or {}).get("fd_table")


def limit(kb) -> int:
    """Deposits from this amount on have a rate of their own, which the branch gives."""
    return int((table(kb) or {}).get("below", MAX_AMOUNT))


def in_range(kb, months: int, days: int) -> bool:
    """Whether the bank takes a deposit for this long; True without a table, where a missing card already decides."""
    t = table(kb)
    if not t:
        return True
    return timedelta(days=t.get("min_days", 7)) <= _ends(months, days) - _DAY_ONE and _ends(months, days) <= _ends(*t["bands"][-1]["upto"])


def rate_for(kb, months: int, days: int, senior: bool) -> tuple[Decimal, dict] | None:
    """The approved rate for any length of time, and the card to name as its source."""
    t = table(kb)
    if not t:
        return None if days else month_card(kb, months, senior)
    if not in_range(kb, months, days):
        return None
    row = next(b for b in t["bands"] if _ends(months, days) <= _ends(*b["upto"]))
    n = months + -(-days // 30)
    own = [c for c in kb.cards if c["id"].startswith("fd_rate_") and any(a <= n <= b for a, b in c.get("tenure_bands") or ())]
    card = next((c for c in own if (c.get("audience") == "senior_citizen") is senior), None) or next(iter(own), None) or kb.by_id("fd_basics")
    return (Decimal(str(row["senior" if senior else "rate"])), card) if card else None


def grown(amount: int, rate: Decimal, months: int, days: int) -> Decimal:
    """Interest added every quarter; below six months it is simple interest, as nothing is added in between."""
    years = Decimal(months) / 12 + Decimal(days) / 365
    if years < Decimal("0.5"):
        return (Decimal(amount) * (1 + rate / 100 * years)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return (Decimal(amount) * (1 + rate / 400) ** (years * 4)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


# "Kitna jama karun ki 5 saal mein 10 lakh mile?": the sum named is the goal, not what is put in
_GOAL = re.compile(r"(?:\bkitn\w+|\bhow much|कितन\S*|किती|કેટલ\S*)(?:\W+\S+){0,4}?\W+(?:rakh|daal|dal|jama|put|deposit|invest|lagau|fds?\b|एफ ?डी|એફ ?ડી|रख|डाल|जमा|ठेव|भर|રાખ|મૂક|જમા|ભર)", re.I)
_REACH = re.compile(r"\b(to (get|have|reach|make)|so that|taaki|taki|chahiye|mile|milen|mil ja\w*|ban ja\w*|banane|ho ja\w*)\b|ताकि|मिले(?![ंग])|मिलें(?!ग)|मिल जा|चाहिए|बन जा|हो जा|मिळाव|हवे|होतील|જોઈએ|મળે|થાય", re.I)


def goal_asked(text: str) -> bool:
    t = text.lower()
    return bool(_GOAL.search(t) and _REACH.search(t) and amount_in(t) and term_in(t) and not _NOT_PUT.search(t) and not _MONTHLY.search(t))


_MONTHLY = re.compile(r"\b(har|per|every|each|a|prati) (mahin\w*|maheen\w*|month|maah)\b|\bmonthly\b|हर महीन|प्रति माह|हर माह|मासिक|दर महिन|दरमहा|દર મહિન", re.I)
_SPENT = re.compile(r"\b(spen[dt]\w*|kharch\w*|paid|transactions?|statement|gay[aei]|gaya|kist|instal?ments?|charges?|fees?|insurance|bima|policy|rent|bill)\b|खर्च|किस्त|किश्त|हप्त|बीमा|विमा|ખર્ચ|હપ્ત|વીમ|कर्ज|ऋण", re.I)
_RD = re.compile(r"\brd\b|recurring|आरडी|आवर्ती|रिकरिंग|આરડી|રિકરિંગ", re.I)


def monthly_sum(text: str) -> int | None:
    """The amount put away every month ("500 har mahine 2 saal tak"); None when it is not about monthly saving."""
    t = text.lower()
    if not (_MONTHLY.search(t) or _RD.search(t)) or _NOT_PUT.search(t) or _SPENT.search(t) or not term_in(t):
        return None
    if amount := amount_in(without_term(t)):
        return amount
    small = re.search(r"(?<![\d,.])(\d{3})(?![\d,.%])", without_term(t))
    return int(small[1]) if small else None


_SAVINGS = re.compile(r"\bsavings?\b|\bbachat\b|सेविंग|बचत|सेव्हिंग|સેવિંગ|બચત", re.I)
_EARNS = re.compile(r"\b(interest|byaj|vyaj|earn)\b|ब्याज|व्याज|વ્યાજ", re.I)


def savings_asked(text: str) -> bool:
    """ "5 lakh savings mein rakhun to saal ka kitna byaj?"."""
    t = text.lower()
    return bool(_SAVINGS.search(t) and _EARNS.search(t) and amount_in(t) and not (_FD.search(t) or _RD.search(t) or _HELD.search(t) or _NOT_PUT.search(t)))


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
    t = _FAMILY.sub(" ", _NAME.sub(" ", text.lower()))
    if _MONTHLY.search(t):
        return False                             # a sum every month is not one deposit
    if not about_loans and _HOW_MUCH.search(t) and (term_in(t) or years_in(t)) and not (_HELD.search(t) or _NOT_PUT.search(t) or _OTHER_SUM.search(t)) and amount_in(t):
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
