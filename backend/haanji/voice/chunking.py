"""Split a reply so the first sentence can be spoken while the rest is synthesized."""
from __future__ import annotations

import re

_SENT = re.compile(r"(?<=[.?!।])\s+")
MIN_FIRST = 25  # a very short opener ("Ho gaya.") is joined with the next sentence


def first_and_rest(text: str) -> tuple[str, str]:
    parts = [p for p in _SENT.split(text.strip()) if p]
    if len(parts) <= 1:
        return text.strip(), ""
    first, i = parts[0], 1
    while len(first) < MIN_FIRST and i < len(parts) - 1:
        first, i = f"{first} {parts[i]}", i + 1
    return first, " ".join(parts[i:])
