"""Recognise HaanJi's own voice coming back through the caller's microphone.

On laptop speakers the reply leaks into the mic. When speech-to-text returns words that are mostly
HaanJi's last reply, the turn is an echo, not the caller, and is dropped.
"""
from __future__ import annotations

import re

_PUNCT = re.compile(r"[.,!?।;:\"'()\-–—…₹]+")


def _words(text: str) -> list[str]:
    # split on spaces: Devanagari vowel signs are not word characters to a regex, so \w would cut words apart
    return [w for w in _PUNCT.sub(" ", (text or "").lower()).split() if w]


def is_self_echo(heard: str, last_reply: str | None, threshold: float = 0.6) -> bool:
    """True when most words heard (at least four) appear in HaanJi's last reply."""
    said, reply = _words(heard), set(_words(last_reply or ""))
    if len(said) < 4 or not reply:
        return False
    return sum(w in reply for w in said) / len(said) >= threshold
