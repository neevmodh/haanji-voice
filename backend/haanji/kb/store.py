"""Grounded knowledge base built from fact cards.

Every product fact (rate, document list, benefit) is a typed card with its source and
effective date. Answers are rendered from the card's own template, so the agent can only
say numbers that exist in approved content. If nothing matches well enough, the agent says
it doesn't know and offers a transfer instead of guessing.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import yaml

from . import routes

SAMPLE_KB = Path(__file__).resolve().parents[3] / "data" / "kb" / "sample_fact_cards.yaml"
DEFAULT_KB = SAMPLE_KB  # kept for older imports
MIN_SCORE = 0.55
ROUTED = 1.5             # the question names this card's product and what it says: surer than any shared phrase
_STOP = {"a", "an", "the", "is", "what", "of", "for", "to", "in", "on", "ka", "ki", "ke", "kya", "hai", "me", "mein", "my", "i"}
_FILLER = {"chahiye", "nahi", "se", "चाहिए", "नहीं", "से", "account", "accounts", "khata", "खाता", "खाते", "ખાતું", "his", "her", "do", "how", "about", "mera", "mere"}   # shared by any two sentences: not a match on their own

_YEAR = r"year|years|yr|saal|sal|साल|वर्ष\w*|વર્ષ\w*"
_TENURE = re.compile(rf"(\d+)\s*({_YEAR}|month|months|mahine|mahina|महीने|महिने|મહિના)")
_WORD_NUM = {"ek": 1, "do": 2, "teen": 3, "one": 1, "two": 2, "three": 3, "एक": 1, "दो": 2, "तीन": 3,
             "दोन": 2, "એક": 1, "બે": 2, "ત્રણ": 3}
_SENIOR = ("senior", "sr citizen", "buzurg", "वरिष्ठ", "ज्येष्ठ", "जेष्ठ", "सिनियर", "सीनियर", "सिनिअर",
           "બુઝુર્ગ", "સિનિયર", "વરિષ્ઠ", "જ્યેષ્ઠ")


# Speech-to-text spells loanwords with either short or long vowels (सिनियर / सीनियर,
# સિનિયર / સીનિયર). Fold long i/u to short so both spellings match the same alias.
_VOWEL_FOLD = str.maketrans({"ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ી": "િ", "ૂ": "ુ", "ઈ": "ઇ", "ઊ": "ઉ"})


def _norm(text: str) -> str:
    text = text.lower().translate(_VOWEL_FOLD)
    text = re.sub(r"[^\w\u0900-\u0DFF\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_norm_alias = lru_cache(maxsize=8192)(_norm)        # the cards' own words, the same on every search


# Marathi and Gujarati join the case ending to the word: होम लोनचा, એફડીની. Written after _norm, so long i and u are short.
_ENDING = re.compile(r"(?<=[\u0900-\u0aff]{2})(चा|चि|चे|च्या|वर|ला|साठि|નો|નિ|નું|નુ|ના|ને|માં|પર|માટે)$")


def _tenure_months(query: str) -> int | None:
    q = _norm(query)
    for w, n in _WORD_NUM.items():
        w = w.translate(_VOWEL_FOLD)  # the query is folded (तीन -> तिन), so the word must be too
        q = re.sub(rf"(?<![\w\u0900-\u0DFF]){w}(?=\s+({_YEAR}))", str(n), q)
    m = _TENURE.search(q)
    if not m:
        d = re.search(r"(?<!\d)(\d{2,4}) (days?|din|दिन|दिवस|દિવસ)", q)      # "400 days" is a little over 13 months
        return max(1, round(int(d[1]) / 30.4)) if d else None
    n = int(m.group(1))
    return n if m.group(2).startswith(("month", "mahin", "महीन", "महिन", "મહિન")) else n * 12


@dataclass
class Hit:
    card: dict
    score: float


CATEGORIES = {"savings", "current", "deposits", "loans", "mutual_funds", "insurance", "three_in_one", "cards",
              "rates", "faq", "eligibility"}
_REQUIRED_LANGS = ("en", "hinglish", "hi")
_DIGITS = re.compile(r"\d+")
_NATIVE = str.maketrans("०१२३४५६७८९૦૧૨૩૪૫૬૭૮૯", "01234567890123456789")


class KBError(ValueError):
    pass


def card_values(card: dict) -> list[str]:
    """Every approved value of a card as text (a card holds one value or several named ones)."""
    v = card["value"]
    vals = [str(x) for x in v.values()] if isinstance(v, dict) else [str(v)]
    if "tenure_months" in card:
        vals += [str(card["tenure_months"]), str(card["tenure_months"] // 12)]
    return vals


def validate(cards: list[dict], effective_date: str | None = None) -> None:
    """Refuse to load a knowledge base that could make the agent say an unapproved number.

    A sentence may only contain a digit that is part of the card's own value(s), so a rate,
    fee, age or tenure can't be typed into the wording and drift from the source data."""
    seen = set()
    for c in cards:
        cid = c.get("id", "?")
        for key in ("id", "category", "aliases", "value", "source", "say"):
            if key not in c:
                raise KBError(f"{cid}: missing '{key}'")
        if cid in seen:
            raise KBError(f"{cid}: duplicate id")
        seen.add(cid)
        if c["category"] not in CATEGORIES:
            raise KBError(f"{cid}: unknown category {c['category']!r}")
        if not (c["source"].get("doc") and c["source"].get("section")):
            raise KBError(f"{cid}: source needs doc and section")
        if not (c.get("effective_date") or effective_date):
            raise KBError(f"{cid}: no effective date")
        allowed = " ".join(card_values(c))
        for lang, text in c["say"].items():
            try:
                KnowledgeBase.render(c, lang)
            except (KeyError, ValueError, IndexError, AttributeError, TypeError) as exc:
                raise KBError(f"{cid}/{lang}: invalid answer template") from exc
            if lang in _REQUIRED_LANGS or lang in c["say"]:
                bare = re.sub(r"\{\w+\}", "", text).translate(_NATIVE)
                for d in _DIGITS.findall(bare):
                    if d not in allowed:
                        raise KBError(f"{cid}/{lang}: the number {d} is not in the card's approved value")
        missing = [lang for lang in _REQUIRED_LANGS if lang not in c["say"]]
        if missing:
            raise KBError(f"{cid}: no sentence for {missing}")


_LOAN_TYPES = {
    "gold": ("गोल्ड लोन", "ગોલ્ડ લોન"), "personal": ("पर्सनल लोन", "પર્સનલ લોન"), "car": ("कार लोन", "કાર લોન"), "home": ("होम लोन", "હોમ લોન"),
    "business": ("बिज़नेस लोन", "बिझनेस लोन", "બિઝનેસ લોન"), "education": ("एजुकेशन लोन", "એજ્યુકેશન લોન"),
    "consumer durable": ("कंज्यूमर ड्यूरेबल लोन",),
}


def _product_cards(query: str, cards: list[dict]) -> list[dict]:
    """A shared phrase like 'loan eligibility' cannot establish a different product."""
    q = f" {_norm(query)} "
    for name, own_words in _LOAN_TYPES.items():
        terms = (f" {name} loan ", *(f" {_norm(w)}" for w in own_words))      # Marathi and Gujarati add endings: "लोनची"
        if any(term in q for term in terms):
            prefix = name.replace(" ", "_") + "_loan"
            return [c for c in cards if c["id"].startswith(prefix) or any(
                term in f" {_norm(alias)} " for alias in c["aliases"] for term in terms
            )]
    return cards


def _only_the_rate_differs(card: dict, sentence: str) -> bool:
    """A regional sentence is safe for other values when the rate is its only fact: a plain fixed deposit rate card
    (one value, one tenure) and a sentence that fills the rate in and types no other number than the tenure."""
    if "tenure_months" not in card or isinstance(card["value"], dict) or not card["id"].startswith("fd_rate_"):
        return False
    tenure = {str(card["tenure_months"]), str(card["tenure_months"] // 12)}
    bare = re.sub(r"\{value\}", "", sentence).translate(_NATIVE)
    return "{value}" in sentence and "{" not in bare and set(_DIGITS.findall(bare)) <= tenure


_LAKH = re.compile(r"(?<![\d.,])(\d+)(\s*)(lakh|लाख|લાખ)", re.I)
_CRORE = {"lakh": "crore", "लाख": "करोड़", "લાખ": "કરોડ"}


def _own_script(text: str, sentence: str) -> str:
    """A value such as "15 lakh" is stored in Roman letters; inside a Hindi, Marathi or Gujarati sentence it is written
    (and so spoken) in that sentence's own script."""
    if re.search(r"[\u0A80-\u0AFF]", sentence):
        words = {"lakh": "લાખ", "crore": "કરોડ"}
    elif re.search(r"[\u0900-\u097F]", sentence):
        words = {"lakh": "लाख", "crore": "कोटी" if re.search(r"आहे|ळ", sentence) else "करोड़"}
    else:
        return text
    return re.sub(r"(?<=\d )(lakh|crore)\b", lambda m: words[m.group(1).lower()], text, flags=re.I)


def _crores(text: str, lang: str) -> str:
    """Nobody says "500 lakh": whole crores are said as crores. The amount is the same."""
    def fix(m: re.Match) -> str:
        n = int(m.group(1))
        unit = "कोटी" if lang == "mr" and m.group(3) == "लाख" else _CRORE[m.group(3).lower()]
        return f"{n // 100}{m.group(2)}{unit}" if n >= 100 and n % 100 == 0 else m.group(0)
    return _LAKH.sub(fix, text)


# Not offered on any approved card: "crypto mein invest" must not be answered with mutual funds
NOT_SOLD = re.compile(r"crypto|bitcoin|क्रिप्टो|बिटकॉ?इन|ક્રિપ્ટો|બિટકો[ઇઈ]ન", re.I)


# Questions with an answer of their own. Without a card about exactly this, the nearest card would answer something else:
# "nominee kaise change kare" got the general FD card, "card limit badhao" got the card fees.
_OWN_TOPIC = [re.compile(p, re.I) for p in (
    r"nomin|नॉमि|नॉमी|नामांक|नामिनि|નોમિ|વારસદાર",
    r"\blimit\b.{0,15}\b(badha|badhwa|increase|raise|kam kar|change)|\b(increase|raise|change|reduce)\b.{0,25}\blimit\b|(लिमिट|लिमीट).{0,12}(बढ़|बढ|वाढ|कम कर)|(લિમિટ).{0,12}(વધાર|ઘટાડ)",
    r"\b(mobile|phone|email|address|pata)\b( number| id)?.{0,15}\b(change|update|badal\w*)\b|\b(change|update)\b.{0,20}\b(mobile|phone|email|address)\b|"
    r"(मोबाइल|मोबाईल|ईमेल|पता|पत्ता).{0,15}(बदल|अपडेट)|(મોબાઇલ|સરનામું|ઇમેઇલ).{0,15}(બદલ|અપડેટ)",
    # setting a PIN, a login, how much cash a day, when a card or a cheque comes, a credit score, a virtual card, payout every month
    r"\b(pin|password|login|log in|net ?banking)\b|पासवर्ड|लॉगिन|પાસવર્ડ|લૉગિન", r"\b(cibil|credit score)\b|सिबिल|સિબિલ", r"\bvirtual card\b", r"\b(car|bike|vehicle|gaadi|motor|two.?wheeler)\b.{0,12}\b(insurance|bima)\b|\b(insurance|bima)\b.{0,12}\b(car|bike|vehicle|gaadi)\b",
    r"\b(my|mera|meri) (\w+ )?(account|registered|mobile) (\w+ )?(number|no)\b",
    r"\b(atm|cash|withdraw\w*|nika\w*)\b.{0,30}\b(limit|per day|a day|daily|ek din|maximum)\b|\b(limit|per day|daily|ek din|maximum)\b.{0,30}\b(atm|cash|withdraw\w*|nika\w*)\b",
    r"\bcard\b.{0,20}\b(arriv\w*|deliver\w*|kab (tak )?(aa\w*|mil\w*)|kitne din)\b|\bwhen will\b.{0,25}\bcard\b|\bche(que|ck) (status|clear\w*)\b",
    r"\b(fds?|deposits?)\b.{0,25}\btax|\btax\b.{0,20}\b(fds?|deposits?)\b|(एफ ?डी).{0,20}(टैक्स|कर कट)", r"\b(monthly|quarterly)\b.{0,12}\b(interest )?payout\b",
    r"\b(open|close|timings?|hours|khul\w*|band)\b.{0,20}\b(sunday|saturday|holiday)\b|\b(sunday|saturday)\b.{0,25}\b(open|branch|khul\w*|bank)\b",
    r"\bifsc\b|आईएफएससी|આઈએફએસસી", r"\bpassbook\b|पासबुक|પાસબુક", r"\blounge|लाउंज|लाऊंज|લાઉન્જ|લાઉંજ",
    r"\b(nearest|nazdeeki|najdiki)\b.{0,12}\b(branch|atm)\b|\bbranch (timing|address|kahan)|(नज़दीकी|नजदीकी|जवळची|નજીકની).{0,10}(ब्रांच|शाखा|એટીએમ|શાખા|બ્રાન્ચ)",
)]
_CREDIT, _DEBIT = re.compile(r"credit|क्रेडिट|ક્રેડિટ", re.I), re.compile(r"debit|डेबिट|ડેબિટ", re.I)
_CURRENT = re.compile(r"\b(current|business) (account|khata)|chalu khata|(करंट|चालू|करन्ट) (अकाउंट|खात)|ચાલુ ખાત|કરંટ (અકાઉન્ટ|ખાત)", re.I)
_SAVINGS = re.compile(r"saving|bachat|सेविंग|बचत|સેવિંગ|બચત", re.I)


def own_topic(query: str) -> re.Pattern | None:
    """The kind of question only its own card may answer, if this is one."""
    return next((p for p in _OWN_TOPIC if p.search(query)), None)


def _other_product(query: str, card: dict) -> bool:
    """A credit card question is not answered with a debit card, nor a current account question with savings accounts."""
    category = card.get("category")
    credit, debit = bool(_CREDIT.search(query)), bool(_DEBIT.search(query))
    if credit and not debit and re.search(r"card|कार्ड|કાર્ડ", query, re.I) and category not in ("cards", "faq", "rates"):
        return True                       # "best credit card for travel" is not a loan question
    if category == "cards" and credit != debit:
        is_debit = card["id"].startswith("debit_card")
        is_credit = card["id"].startswith(("credit_card", "zenith"))
        return is_debit if credit else is_credit
    return category == "savings" and bool(_CURRENT.search(query)) and not _SAVINGS.search(query)


class KnowledgeBase:
    def __init__(self, path: Path | str | None = None):
        """path, else HAANJI_KB (e.g. AU's cards in data/private/), else the sample cards."""
        self.path = Path(path or os.environ.get("HAANJI_KB") or SAMPLE_KB)
        doc = yaml.safe_load(self.path.read_text())
        self.meta = doc.get("meta", {})
        self.cards: list[dict] = doc["cards"]
        self._merge_regional()
        validate(self.cards, self.meta.get("effective_date"))
        self._remembered = lru_cache(maxsize=64)(self._search)

    def set_cards(self, cards: list[dict]) -> None:
        """Change the cards while calls go on: a new list, so a search that is running keeps the one it started with."""
        self.cards = cards
        self._remembered = lru_cache(maxsize=64)(self._search)

    def _merge_regional(self) -> None:
        """Add each regional pack's aliases and spoken text to the matching cards.

        A pack's sentences were written against the sample cards' values, so a knowledge base
        with other values sets meta.regional_say: false and keeps only the pack's aliases (or
        carries its own mr/gu sentences)."""
        from haanji.lang.packs import load_packs
        take_say = self.meta.get("regional_say", True)
        by_id = {c["id"]: c for c in self.cards}
        for code, pack in load_packs().items():
            for card_id, extra in (pack.get("kb") or {}).items():
                card = by_id.get(card_id)
                if card is None:
                    continue
                card["aliases"] = list(card["aliases"]) + list(extra.get("aliases", []))
                if code not in card["say"] and (take_say or _only_the_rate_differs(card, extra["say"])):
                    card["say"] = {**card["say"], code: extra["say"]}

    def search(self, query: str, k: int = 3) -> list[Hit]:
        """One turn asks for the same sentence several times (routing, specialist, answer): the last few are remembered."""
        return list(self._remembered(query, k))

    def _search(self, query: str, k: int) -> list[Hit]:
        if NOT_SOLD.search(query) or routes.about_another_bank(query):
            return []
        routed = routes.card_for(query)
        if routed == routes.NO_CARD:
            return []
        if card := next((c for i in (routed or "").split("|") if (c := self.by_id(i))), None):      # "a|b": b when the file has no a
            return [Hit(card, ROUTED)]
        if routed and routed.endswith("|" + routes.NO_CARD):      # "a|-": the honest "I don't know" when the file has no a
            return []
        q = _norm(query)
        q_tokens = set(q.split())
        # Keep exact aliases, but also match product and attribute across possessives.
        compact = " ".join(t for t in q.split() if t not in {"ka", "ki", "ke", "का", "के", "कि"})
        bare = " ".join(_ENDING.sub("", t) for t in q.split())
        tenure = _tenure_months(query)
        senior = any(w.translate(_VOWEL_FOLD) in q for w in _SENIOR)
        hits = []
        topic = own_topic(query)
        for card in _product_cards(query, self.cards):
            if _other_product(query, card) or (topic and not topic.search(" ".join([*card["aliases"], card.get("say", {}).get("en", "")]))):
                continue
            best = 0.0
            for alias in card["aliases"]:
                a = _norm_alias(alias)
                if a and (f" {a} " in f" {q} " or f" {a} " in f" {compact} " or f" {a} " in f" {bare} "):  # whole words: "rd" must not match inside "card"
                    s = 1.0 + len(a) / 200
                else:
                    a_tokens = set(a.split())
                    if not (a_tokens & q_tokens) - _STOP:
                        continue  # look-alike strings with no real word in common never answer
                    overlap = len(a_tokens & q_tokens) / max(1, len(a_tokens))
                    fuzzy = max((SequenceMatcher(None, a, q[i:i + len(a)]).ratio()
                                 for i in range(0, max(1, len(q) - len(a) + 1), 2)), default=0)
                    if not (a_tokens & q_tokens) - _STOP - _FILLER and not any(
                            len(x) >= 4 and SequenceMatcher(None, x, y).ratio() >= 0.8
                            for x in a_tokens - _STOP - _FILLER for y in q_tokens - _STOP - _FILLER):
                        continue  # only "chahiye" in common, and no misspelt product word ("persnal"): background talk
                    s = max(overlap * 0.9, fuzzy * 0.85)
                best = max(best, s)
            in_band = tenure is not None and (card.get("tenure_months") == tenure or any(
                lo <= tenure <= hi for lo, hi in card.get("tenure_bands", ())))  # "40 months" is in the 37-45 band
            if in_band and re.search(
                r"\bfd\b|\bfixed deposit\b|एफडि|\bdeposit options\b", q
            ) and not re.search(r"premature|penalty|तोड़|overdraft|recurring", q):
                best = max(best, 1.0)
            if ("tenure_months" in card or "tenure_bands" in card) and tenure is not None:
                best += 0.3 if in_band else -0.3
            elif tenure is not None and card["category"] == "deposits":
                best -= 0.1  # "FD options for three years": the 3-year rate, not the general FD card
            if card.get("audience") == "senior_citizen":
                # a senior who names another tenure needs that tenure's card, not the one-year senior card
                other_tenure = tenure is not None and "tenure_months" in card and not in_band
                best += (0.0 if other_tenure else 0.3) if senior else -0.2
            elif card.get("audience") == "general" and senior:
                best -= 0.3
            hits.append(Hit(card, round(best, 3)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return [h for h in hits if h.score >= MIN_SCORE and (h.score >= 1.0 or routes.same_subject(query, h.card))][:k]

    def index_for(self, question: str, cards: list[dict] | None = None, limit: int = 160) -> list[dict]:
        """The cards a selector is shown. A small knowledge base is shown whole, so a bad keyword match cannot hide the
        right card; a large one is cut to the lexical shortlist."""
        cards = [c for c in _product_cards(question, self.cards if cards is None else cards) if not _other_product(question, c)]
        if len(cards) <= limit:
            return cards
        return [h.card for h in self.search(question, k=12)]

    def by_id(self, card_id: str) -> dict:
        return next((c for c in self.cards if c["id"] == card_id), None)

    def recommend(self, need: str) -> list[dict]:
        return [c for c in self.cards if need in c.get("recommend_for", [])]

    @staticmethod
    def render(card: dict, lang: str) -> str:
        say, v = card["say"], card["value"]
        fields = {**v, "value": v} if isinstance(v, dict) else {"value": v}
        # Marathi and Gujarati callers get Hindi before English when a card has no sentence of their own
        text = say.get(lang) or (say.get("hi") if lang in ("mr", "gu") else None) or say["en"]
        return _own_script(_crores(text.format(**fields), lang), text)

    @staticmethod
    def citation(card: dict) -> str:
        src = card["source"]
        return f'{src["doc"]} — {src["section"]}'
