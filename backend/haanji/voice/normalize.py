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
