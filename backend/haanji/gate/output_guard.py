"""Output guard: a sentence a language model wrote may only say what the system already said.

`check(text, facts, lang)` is a pure function with no model and no network. `facts` are the deterministic
sentences of this turn (the template's reply, the cited knowledge card, the gate's data). A candidate is
rejected, and the caller then hears the template instead, when it:
  - says a number, date or month that the facts do not (digits, "21,819", "twenty-one thousand", "do lakh"),
  - contains a long digit run that is not in the facts (a full card or account number),
  - asks the caller to say a PIN, OTP, CVV or password aloud,
  - promises something ("guaranteed", "pakka", "approved"),
  - claims an action was done ("ho gaya", "done") without an EXECUTED decision this turn,
  - is in the wrong script for the reply language, or runs past 2 sentences / 220 characters.

Small number words that are really ordinary words ("one moment", "do minute", "ek second") are not read as
amounts: a number word under ten counts only next to a scale (lakh, sau...) or a unit (rupees, saal, din...).
Marathi and Gujarati number words are not parsed; their digits are checked as for any language.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from haanji.dialogue.speech import number_words
from haanji.gate.masking import _LONG_DIGITS, redact
from haanji.lang.digits import normalize_spoken_digits

MAX_SENTENCES = 2
MAX_CHARS = 220


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str = ""

    def __bool__(self) -> bool:
        return self.ok


def _fold(text: str) -> str:
    """Lower-case, no nukta, chandrabindu = anusvara: the spellings of one Hindi word compare equal."""
    t = unicodedata.normalize("NFC", text.lower()).replace("ँ", "ं")
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", t).replace("़", ""))


# ---------------------------------------------------------------- numbers
_SCALES = {"hundred": 100, "sau": 100, "सौ": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000, "हज़ार": 1000,
           "हजार": 1000, "lakh": 100_000, "lac": 100_000, "लाख": 100_000, "crore": 10_000_000, "karod": 10_000_000,
           "करोड़": 10_000_000, "million": 1_000_000}
_UNIT_WORDS = {"rupees", "rupee", "rupaye", "rupaya", "रुपये", "रुपए", "percent", "prati", "pratishat", "प्रतिशत", "%",
               "saal", "sal", "साल", "year", "years", "din", "दिन", "day", "days", "mahine", "mahina", "महीने", "महीना",
               "month", "months", "emi", "emis", "attempts", "attempt", "koshish", "कोशिश", "ghante", "घंटे", "hours"}


@lru_cache(maxsize=1)
def _units() -> dict[str, int]:
    out: dict[str, int] = {}
    for lang in ("en", "hinglish", "hi"):
        for n in range(100):
            out[_fold(number_words(n, lang))] = n
    return out


@lru_cache(maxsize=1)
def _scales() -> dict[str, int]:
    return {_fold(k): v for k, v in _SCALES.items()}


def _canon(raw: str) -> str:
    raw = raw.replace(",", "").rstrip(".")
    if len(raw) > 1 and raw.startswith("0") and "." not in raw:
        return raw                       # a card ending such as 0753 is a string, not the number 753
    return format(Decimal(raw).normalize(), "f")


def numbers(text: str) -> set[str]:
    """Every number in the text, as a canonical string: digits (any grouping) and number words."""
    t = normalize_spoken_digits(text)
    found = {_canon(m) for m in re.findall(r"\d[\d,]*(?:\.\d+)?", t)}
    toks = [_fold(w.strip(".,!?।;:()\"'“”‘’")) for w in t.split()]
    units, scales = _units(), _scales()
    i = 0
    while i < len(toks):
        if toks[i] not in units and toks[i] not in scales:
            i += 1
            continue
        j, cur, total, scaled = i, 0, 0, False
        while j < len(toks) and (toks[j] in units or toks[j] in scales):
            if toks[j] in units:
                cur += units[toks[j]]
            elif scales[toks[j]] == 100:
                cur, scaled = (cur or 1) * 100, True
            else:
                total, cur, scaled = total + (cur or 1) * scales[toks[j]], 0, True
            j += 1
        value = total + cur
        nxt = toks[j] if j < len(toks) else ""
        if j - i > 1 or scaled or value >= 10 or nxt in _UNIT_WORDS:   # "one moment" is not an amount
            found.add(str(value))
        i = j
    return found


# ---------------------------------------------------------------- dates, secrets, promises, outcomes
_MONTHS = {_fold(m) for m in (
    "january february march april june july august september october november december "
    "जनवरी फ़रवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर सितम्बर अक्टूबर नवंबर नवम्बर दिसंबर दिसम्बर").split()}

_SECRET = re.compile(r"(?<![a-z])(otp|pin|cvv|mpin|password|passcode)(?![a-z])|ओटीपी|ओ टी पी|पिन|पासवर्ड|पासकोड|सीवीवी|"
                     r"ઓટીપી|પિન|પાસવર્ડ")
_ASK = re.compile(r"(?<![a-z])(tell|say|share|give|read|provide|speak|enter it aloud)(?![a-z])|bata|bol(?!d)|bolo|"
                  r"dijiye|dijiyega|sunao|btao|shayr|बता|बोल|दीजिए|दीजिये|सुना|कहिए|शेयर|सांग|आपो|કહો|બતાવો|જણાવો|આપો")
_PROMISE = ("guaranteed", "guarantee", "assured", "approved", "pakka", "पक्का", "गारंटी", "मंजूर", "मंज़ूर")
_OUTCOME = (re.compile(r"(?<![a-z])(done|completed|successfully)(?![a-z])"),
            re.compile(r"has been (blocked|unblocked|cancelled|activated|disabled|enabled|changed|updated)"),
            re.compile(r"ho gaya|ho gayi|ho gaye|kar diya|kar di(?![a-z])|हो गया|हो गई|हो गयी|हो गए|कर दिया|कर दी"))


# ---------------------------------------------------------------- script and length
_DEV, _GUJ = re.compile(r"[ऀ-ॿ]"), re.compile(r"[઀-૿]")
_OTHER_INDIC = re.compile(r"[ঀ-੿଀-෿]")
_SCRIPT = {"hi": _DEV, "mr": _DEV, "gu": _GUJ}


def _script_ok(text: str, lang: str) -> bool:
    if lang not in _SCRIPT:                                             # en, hinglish: Roman letters only
        return not (_DEV.search(text) or _GUJ.search(text) or _OTHER_INDIC.search(text))
    own = len(_SCRIPT[lang].findall(text))
    other = len(_GUJ.findall(text) if lang != "gu" else _DEV.findall(text)) + len(_OTHER_INDIC.findall(text))
    # Roman words are fine for brand names and acronyms (AU, EMI, HaanJi), not for sentences
    latin = sum(len(w) for w in re.findall(r"[A-Za-z]+", text) if not (w.isupper() or w.lower() == "haanji"))
    return other == 0 and own > 0 and own / (own + latin) >= 0.6


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s]


# ---------------------------------------------------------------- the check
def check(text: str, facts: Iterable, lang: str, *, executed: bool = False, max_sentences: int | None = None,
          max_chars: int | None = None) -> Verdict:
    """Is `text` safe to say in place of the template? `facts` are this turn's deterministic sentences and values.
    The length limits can be raised by a caller whose template is itself longer (a list of transactions)."""
    text = (text or "").strip()
    if not text:
        return Verdict(False, "empty")
    known = " ".join(str(f) for f in facts)
    if len(_sentences(text)) > (max_sentences or MAX_SENTENCES) or len(text) > (max_chars or MAX_CHARS):
        return Verdict(False, "length")
    if not _script_ok(text, lang):
        return Verdict(False, f"script: not {lang}")
    spoken = normalize_spoken_digits(text)
    allowed_runs = {re.sub(r"\D", "", m.group(0)) for m in _LONG_DIGITS.finditer(normalize_spoken_digits(known))}
    for m in _LONG_DIGITS.finditer(spoken):
        if re.sub(r"\D", "", m.group(0)) not in allowed_runs:
            return Verdict(False, "full_number: a long number that was not given")
    extra = numbers(text) - numbers(known)
    if extra:
        return Verdict(False, f"number: {', '.join(sorted(extra))} is not in this turn's facts")
    folded, folded_known = _fold(text), _fold(known)
    months = {w for w in re.findall(r"[^\W\d_]+", folded) if w in _MONTHS}
    if months - {w for w in re.findall(r"[^\W\d_]+", folded_known) if w in _MONTHS}:
        return Verdict(False, "date: a month that is not in this turn's facts")
    if _SECRET.search(folded) and _ASK.search(folded):
        return Verdict(False, "secret: asks the caller to say a PIN, OTP, CVV or password")
    for word in _PROMISE:
        if _fold(word) in folded and _fold(word) not in folded_known:
            return Verdict(False, f"promise: '{word}'")
    if not executed:
        for pattern in _OUTCOME:
            hit = pattern.search(folded)
            if hit and hit.group(0) not in folded_known:
                return Verdict(False, f"outcome: '{hit.group(0)}' without a completed action")
    return Verdict(True)


def record(ledger, call_id: str, *, model: str, ms: float, verdict: Verdict, candidate: str) -> None:
    """One ledger `llm_turn` event per candidate: the verdict, why, and the candidate with secrets and long numbers removed."""
    ledger.append("llm_turn", {"call_id": call_id, "model": model, "ms": round(ms, 1),
                               "verdict": "accepted" if verdict.ok else "rejected", "reason": verdict.reason,
                               "candidate": redact(candidate)})
