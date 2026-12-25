"""Text fixes for speech, applied only to what is sent to the voice, never to what is shown or logged.

A pronunciation dictionary on Sarvam's side (SARVAM_TTS_DICT_ID, `haanji voice-dict`) is the proper fix.
Without one, the same words are spelled out here: "EMI" becomes "E M I" and "AU Bank" becomes "A U Bank",
using the English block of data/lang/pronunciations.json, so the two never disagree.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DICT = Path(__file__).resolve().parents[3] / "data" / "lang" / "pronunciations.json"


@lru_cache(maxsize=1)
def _pattern() -> tuple[re.Pattern, dict[str, str]]:
    block = json.loads(DICT.read_text(encoding="utf-8"))["pronunciations"]["en-IN"]
    spoken = {w: s for w, s in block.items() if w != s}
    # longest first, so "AU Bank" wins over "AU"; whole words only, so "FDs" and "PAYMENTS" are left alone
    alt = "|".join(re.escape(w) for w in sorted(spoken, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9])({alt})(?![A-Za-z0-9])"), spoken


def speakable(text: str) -> str:
    """The text as it should be sent to speech when no pronunciation dictionary is in use."""
    pattern, spoken = _pattern()
    return pattern.sub(lambda m: spoken[m.group(1)], text)


_RUPEES = re.compile(r"(?:₹|Rs\.?)\s?(\d[\d,]*)(?:\.(\d{2}))?(?![\d,]*\d)")
_REFERENCE = re.compile(r"\b([A-Z]{2,})-(?=\d)")


def indian_english(text: str) -> str:
    """Amounts from one lakh up as an Indian speaker says them: a voice that reads "₹2,00,000" as "two hundred
    thousand" says "2 lakh rupees" instead. Smaller amounts are left alone; every rupee and paisa is kept."""
    def say(m: re.Match) -> str:
        n = int(m.group(1).replace(",", ""))
        if n < 100_000:
            return m.group(0)
        crore, lakh, thousand, rest = n // 10_000_000, n // 100_000 % 100, n // 1000 % 100, n % 1000
        parts = [f"{v} {unit}" for v, unit in ((crore, "crore"), (lakh, "lakh"), (thousand, "thousand")) if v]
        paise = int(m.group(2) or 0)
        return " ".join(parts + ([str(rest)] if rest else [])) + " rupees" + (f" and {paise} paise" if paise else "")
    return _RUPEES.sub(say, text)


def plain_references(text: str) -> str:
    """"HJ-48213" without the hyphen, which some voices read aloud."""
    return _REFERENCE.sub(r"\1 ", text)
