"""Deterministic yes/no detection for confirmations.

A sensitive action runs only when the caller's own words are an unambiguous "yes".
The language model never decides this: the gate reads the raw transcript itself.
"""
from __future__ import annotations

import re
from enum import Enum


class Answer(str, Enum):
    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"


# Pure affirmations: "haan nahi" (affirmation + negation) stays unclear.
_YES = [
    r"yes", r"yeah", r"yep", r"sure", r"ok(ay)?", r"confirm(ed)?",
    r"haa+n?", r"ha+", r"haanji", r"han ji", r"ji haa*n", r"bilkul", r"theek hai", r"thik hai",
    r"zaroor", r"sahi hai",
    r"हाँ", r"हां", r"जी हाँ", r"जी", r"ठीक है", r"बिल्कुल", r"ज़रूर",
]
# Action verbs: yes on their own, but "mat karo" (negation + verb) is a no.
_DO = [r"go ahead", r"do it", r"please do", r"kar do", r"kardo", r"karo", r"kar dijiye", r"कर दो", r"कर दीजिए"]
_NO = [
    r"no", r"nope", r"don'?t", r"do not", r"cancel", r"stop", r"wait", r"not now",
    r"nahi+n?", r"nahin", r"na+", r"mat", r"ruko", r"rukiye", r"rehne do", r"cancel karo",
    r"नहीं", r"ना", r"मत", r"रुको", r"रुकिए", r"रहने दो",
]


def _compile(words: list[str]) -> re.Pattern:
    # word boundaries that also work for Devanagari (no \b support for combining marks)
    return re.compile(r"(?<![\wऀ-ॿ])(" + "|".join(words) + r")(?![\wऀ-ॿ])", re.IGNORECASE)


_YES_RE, _DO_RE, _NO_RE = _compile(_YES), _compile(_DO), _compile(_NO)


def classify(utterance: str) -> Answer:
    text = utterance.strip().lower()
    if not text:
        return Answer.UNCLEAR
    yes, do, no = bool(_YES_RE.search(text)), bool(_DO_RE.search(text)), bool(_NO_RE.search(text))
    if no:
        return Answer.UNCLEAR if yes else Answer.NO
    if yes or do:
        return Answer.YES
    return Answer.UNCLEAR
