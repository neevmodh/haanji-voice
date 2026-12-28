"""Turn digits that callers *say* into digits the system can check.

On a phone line people say "one three six two", "ek teen chhe do", "double five",
"एक तीन छह दो" or write native numerals like "१३६२" / "૧૩૬૨". Speech-to-text often
keeps them as words. Runs of three or more digit words become a digit string, so a
lone "do" in "kar do" (Hindi "give/do") or "one" in "which one" is never touched.
"""
from __future__ import annotations

import re
import unicodedata

_WORDS: dict[str, int] = {}


def _add(digit: int, *forms: str) -> None:
    for f in forms:
        _WORDS[f] = digit


# English
_add(0, "zero", "oh", "o")
_add(1, "one"); _add(2, "two"); _add(3, "three"); _add(4, "four"); _add(5, "five")
_add(6, "six"); _add(7, "seven"); _add(8, "eight"); _add(9, "nine")
# Hindi / Hinglish in Roman script (common spellings speech-to-text produces)
_add(0, "shunya", "shoonya", "sunya")
_add(1, "ek", "aek")
_add(2, "do", "doh", "dho")
_add(3, "teen", "tin", "theen")
_add(4, "char", "chaar", "chār")
_add(5, "paanch", "panch", "pach", "paach")
_add(6, "chhe", "chhah", "chah", "chheh", "che", "chhai", "chhey")
_add(7, "saat", "sat")
_add(8, "aath", "ath")
_add(9, "nau", "nao", "nav")
# Punjabi in Roman script (as speech-to-text writes it on a phone line)
_add(1, "ikk", "ik"); _add(3, "tinn", "trai"); _add(5, "panj", "punj"); _add(7, "satt"); _add(8, "atth")
_add(9, "nauh")
# Gujarati / Marathi in Roman script
_add(2, "be", "don"); _add(3, "tran", "tran"); _add(5, "paanch"); _add(6, "chha", "saha"); _add(9, "nava", "nau")
# Devanagari: Hindi and Marathi
_add(0, "शून्य", "जीरो", "ज़ीरो", "ज़ीरो"); _add(1, "एक"); _add(2, "दो", "दोन"); _add(3, "तीन", "त्रण"); _add(4, "चार")
_add(5, "पांच", "पाँच", "पाच"); _add(6, "छह", "छः", "छै", "छे", "सहा"); _add(7, "सात"); _add(8, "आठ")
_add(9, "नौ", "नऊ")
# Gujarati script
_add(0, "શૂન્ય"); _add(1, "એક"); _add(2, "બે"); _add(3, "ત્રણ"); _add(4, "ચાર"); _add(5, "પાંચ")
_add(6, "છ"); _add(7, "સાત"); _add(8, "આઠ"); _add(9, "નવ")

_MULT = {"double": 2, "triple": 3, "dabal": 2, "dubble": 2, "डबल": 2, "ट्रिपल": 3, "ડબલ": 2}
_INDIC = r"ऀ-෿"
_TOKEN = re.compile(rf"[\w{_INDIC}]+|[^\w{_INDIC}]+")
_GLUE = re.compile(r"^[\s,.\-]*$")       # what may sit between digits in one run
_AMBIGUOUS_ALONE = {"o", "oh", "sat", "tin", "be", "che", "do", "don", "nav", "ath", "pach", "ik"}


def native_to_ascii(text: str) -> str:
    """१२३ / ૧૨૩ / ১২৩ / ௧௨௩ … → 123."""
    return "".join(str(unicodedata.decimal(c)) if c.isdigit() and not c.isascii() else c for c in text)


def _digits_of(tok: str) -> str | None:
    low = tok.lower()
    if tok.isascii() and tok.isdigit():
        return tok
    if low in _WORDS:
        return str(_WORDS[low])
    return None


def normalize_spoken_digits(text: str) -> str:
    text = native_to_ascii(text)
    toks = _TOKEN.findall(text)
    out: list[str] = []
    i = 0
    while i < len(toks):
        if _GLUE.match(toks[i]):             # spaces before a run stay: "E one two three" -> "E 123", not "E123"
            out.append(toks[i])
            i += 1
            continue
        run, j, words_in_run, pending_mult = "", i, 0, 1
        last_end = i
        while j < len(toks):
            t = toks[j]
            if _GLUE.match(t):
                j += 1
                continue
            low = t.lower()
            if low in _MULT:
                pending_mult = _MULT[low]
                j += 1
                continue
            d = _digits_of(t)
            if d is None:
                break
            run += d * pending_mult if len(d) == 1 else d
            pending_mult = 1
            words_in_run += 0 if t.isdigit() else 1
            j += 1
            last_end = j
        if len(run) >= 3 and words_in_run and last_end > i:
            out.append(run)
            # keep the separator that followed the run
            i = last_end
        else:
            out.append(toks[i])
            i += 1
    return "".join(out)
