"""Number words before a unit become figures: "seventy three thousand" -> "73 thousand", "पैंतालीस लाख" -> "45 लाख".

The rules downstream read one number word before lakh, thousand, percent or years. "Seventy three thousand" was read as three
thousand on a real call (27 Dec 2026). Nothing is guessed: a run of words that is not one number stays as it was said.
"""
from __future__ import annotations

import re
import unicodedata

_MR = """एक दोन तीन चार पाच सहा सात आठ नऊ दहा अकरा बारा तेरा चौदा पंधरा सोळा सतरा अठरा एकोणीस वीस एकवीस बावीस तेवीस चोवीस पंचवीस
सव्वीस सत्तावीस अठ्ठावीस एकोणतीस तीस एकतीस बत्तीस तेहेतीस चौतीस पस्तीस छत्तीस सदतीस अडतीस एकोणचाळीस चाळीस एक्केचाळीस बेचाळीस
त्रेचाळीस चव्वेचाळीस पंचेचाळीस सेहेचाळीस सत्तेचाळीस अठ्ठेचाळीस एकोणपन्नास पन्नास एक्कावन्न बावन्न त्रेपन्न चोपन्न पंचावन्न छप्पन्न
सत्तावन्न अठ्ठावन्न एकोणसाठ साठ एकसष्ट बासष्ट त्रेसष्ट चौसष्ट पासष्ट सहासष्ट सदुसष्ट अडुसष्ट एकोणसत्तर सत्तर एक्काहत्तर बाहत्तर
त्र्याहत्तर चौऱ्याहत्तर पंच्याहत्तर शहात्तर सत्त्याहत्तर अठ्ठ्याहत्तर एकोणऐंशी ऐंशी एक्क्याऐंशी ब्याऐंशी त्र्याऐंशी चौऱ्याऐंशी
पंच्याऐंशी शहाऐंशी सत्त्याऐंशी अठ्ठ्याऐंशी एकोणनव्वद नव्वद एक्क्याण्णव ब्याण्णव त्र्याण्णव चौऱ्याण्णव पंच्याण्णव शहाण्णव
सत्त्याण्णव अठ्ठ्याण्णव नव्व्याण्णव""".split()
_GU = """એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ દસ અગિયાર બાર તેર ચૌદ પંદર સોળ સત્તર અઢાર ઓગણીસ વીસ એકવીસ બાવીસ ત્રેવીસ ચોવીસ પચ્ચીસ
છવ્વીસ સત્તાવીસ અઠ્ઠાવીસ ઓગણત્રીસ ત્રીસ એકત્રીસ બત્રીસ તેત્રીસ ચોત્રીસ પાંત્રીસ છત્રીસ સાડત્રીસ આડત્રીસ ઓગણચાલીસ ચાલીસ એકતાલીસ
બેતાલીસ તેતાલીસ ચુંમાલીસ પિસ્તાલીસ છેતાલીસ સુડતાલીસ અડતાલીસ ઓગણપચાસ પચાસ એકાવન બાવન ત્રેપન ચોપન પંચાવન છપ્પન સત્તાવન અઠ્ઠાવન
ઓગણસાઠ સાઠ એકસઠ બાસઠ ત્રેસઠ ચોસઠ પાંસઠ છાસઠ સડસઠ અડસઠ ઓગણસિત્તેર સિત્તેર એકોતેર બોતેર તોતેર ચુમોતેર પંચોતેર છોતેર સિત્યોતેર
ઇઠ્યોતેર ઓગણાએંસી એંસી એક્યાસી બ્યાસી ત્યાસી ચોર્યાસી પંચાસી છ્યાસી સત્યાસી અઠ્યાસી નેવ્યાસી નેવું એકાણું બાણું ત્રાણું ચોરાણું
પંચાણું છન્નું સત્તાણું અઠ્ઠાણું નવ્વાણું""".split()
assert len(_MR) == 99 and len(_GU) == 99

_HUNDRED = {"hundred", "sau", "सौ", "સો"}
_WHOLE_HUNDREDS = {w: 100 * n for words, first in (("एकशे दोनशे तीनशे चारशे पाचशे सहाशे सातशे आठशे नऊशे", 1), ("બસો ત્રણસો ચારસો પાંચસો છસો સાતસો આઠસો નવસો", 2))
                   for n, w in enumerate(words.split(), first)} | {"शंभर": 100}
_HALF = {"sadhe", "saadhe", "साढ़े", "साडे", "સાડા"}
_POINT = {"point", "पॉइंट", "पॉईंट", "दशमलव", "પોઇન્ટ", "પોઈન્ટ"}
_AND = {"and", "aur", "और", "आणि", "અને"}
_SCALE = r"thousand|haz+a+r|lakhs?|lacs?|crores?|karod|हज़ार|हज़ार|हजार|लाख|करोड़|करोड़|कोटी|હજાર|લાખ|કરોડ"
_AFTER = re.compile(rf"[\s-]*(?:(?P<scale>{_SCALE})|%|per ?cent|pratishat|takk?[ae]|rupees?|rupaye?|years?|yrs?|saal|sal|months?|mahin|days?|din\b|"
                    r"प्रतिशत|फीसदी|परसेंट|टक्के|रुपय|रुपए|साल|वर्ष|महीन|महिन|दिन|दिवस|ટકા|રૂપિયા|વર્ષ|મહિન|દિવસ)", re.I)
_WORD = re.compile(r"\d[\d,]*(?:\.\d+)?|[a-z]+|[\u0900-\u097F]+|[\u0A80-\u0AFF]+", re.I)


def _fold(w: str) -> str:
    """One spelling for the many ways a word is written: "paintalis" and "paintaalees", "तिहत्तर" with or without a dot."""
    w = unicodedata.normalize("NFD", w.lower()).replace("\u093c", "").replace("\u0901", "\u0902")
    return re.sub(r"([a-z])\1", r"\1", w.replace("ee", "i").replace("oo", "u")) if w.isascii() else w


def _table() -> dict[str, float]:
    from haanji.dialogue.fd_quote import UNITS
    from haanji.dialogue.speech import _EN_ONES, _EN_TENS, _HI_DEVA, _HI_ROMAN
    t: dict[str, float] = {}
    for words, first in ((_HI_ROMAN[1:], 1), (_HI_DEVA[1:], 1), (_MR, 1), (_GU, 1), (_EN_ONES[1:], 1)):
        for n, w in enumerate(words, first):
            t.setdefault(_fold(w), n)
    t.update({_fold(w): 10 * i for i, w in enumerate(_EN_TENS) if i > 1})
    t.update({_fold(w): v for w, v in UNITS.items()})
    return t


_NUMBERS: dict[str, float] = {}


def _value(w: str) -> float | None:
    if not _NUMBERS:
        _NUMBERS.update(_table())
    return _WHOLE_HUNDREDS.get(w) or _NUMBERS.get(_fold(w))


def _run(words: list[re.Match], i: int, text: str) -> tuple[float, int, bool] | None:
    """The one number that starts at word i: its value, the word after it, and whether the older rules could read it alone."""
    from haanji.dialogue.fd_quote import UNITS
    total, last, j, half = 0.0, None, i, False
    while j < len(words):
        w = words[j].group().lower()
        if j > i and not re.fullmatch(r"[\s-]*", text[words[j - 1].end():words[j].start()]):
            break
        if w in _HALF and j == i:
            half, j = True, j + 1
            continue
        if w in _HUNDRED:
            if last is not None and last >= 100:
                return None
            total, last, j = (total or 1) * 100, 100, j + 1
            continue
        if w in _AND and last == 100 and j + 1 < len(words) and _value(words[j + 1].group().lower()):
            j += 1
            continue
        v = float(w.replace(",", "")) if w[0].isdigit() else _value(w)
        if v is None:
            break
        if last is not None and not (last >= 100 and v < 100 or last < 100 and last % 10 == 0 and 20 <= last and v < 10):
            return None                              # "twenty twenty five": not one number
        total, last, j = total + v, v, j + 1
    if last is None:
        return None
    alone = j - i == 1 and (words[i].group()[0].isdigit() or words[i].group().lower() in UNITS) or half and j - i == 2 and words[i + 1].group().lower() in UNITS
    if j < len(words) and words[j].group().lower() in _POINT:
        after, k = "", j + 1
        while k < len(words) and len(after) < 2 and (v := (_value(words[k].group().lower()) if not words[k].group().isdigit() else int(words[k].group()))) is not None and v < 10:
            after, k = after + str(int(v)), k + 1
        if after:
            return float(f"{int(total)}.{after}"), k, False
    return total + (0.5 if half else 0), j, alone


def in_figures(text: str) -> str:
    text = re.sub(r"(?<![\u0900-\u0AFF])(साडे|साढ़े|સાડા)(?=[\u0900-\u0AFF])", r"\1 ", text)      # "साडेचार" is four and a half, written as one word
    words, found, i = list(_WORD.finditer(text)), [], 0
    while i < len(words):
        got = _run(words, i, text)
        if got is None:
            i += 1
            continue
        value, j, alone = got
        unit = _AFTER.match(text, words[j - 1].end())
        if unit or (not alone and value >= 100 and value == int(value)):
            found.append((words[i].start(), words[j - 1].end(), value, alone, bool(unit and unit["scale"])))
        i = max(j, i + 1)
    # "one lakh" stays as said unless the other part of the same sum is in figures: "one lakh 25 thousand" is one amount
    scaled = [f for f in found if f[4]]
    mixed = len(scaled) > 1 and any(not f[3] or text[f[0]].isdigit() for f in scaled)
    for start, end, value, alone, scale in reversed(found):
        if not text[start:end].replace(",", "").replace(".", "").isdigit() and (not alone or (mixed and scale)):
            text = f"{text[:start]}{value:g}{'' if text[end:end + 1] != '-' else ' '}{text[end:].lstrip('-') if text[end:end + 1] == '-' else text[end:]}"
    return text


def only_number(text: str) -> int | None:
    """73 for "Seventy three." and nothing else; None for anything longer, or with a unit."""
    words = list(_WORD.finditer(text))
    got = _run(words, 0, text) if words else None
    return int(got[0]) if got and got[1] == len(words) and got[0] == int(got[0]) else None


def only_scale(text: str) -> str | None:
    m = re.fullmatch(rf"\W*({_SCALE})\W*", text, re.I)
    return m[1] if m else None
