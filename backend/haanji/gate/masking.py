"""Masking and redaction.

Full account or card numbers are never spoken, shown to the language model or logged.
Only the last four digits leave the Policy Gate.
"""
from __future__ import annotations

import re

from haanji.lang.digits import normalize_spoken_digits

_SECRET_WORDS = r"(otp|pin|cvv|password|passcode|mpin|ओटीपी|पिन|पासवर्ड)"
# a secret word followed (within a few tokens) by digits
_SECRET_NEAR_DIGITS = re.compile(_SECRET_WORDS + r"[^0-9]{0,20}(\d[\d\s-]{2,})", re.IGNORECASE)
_LONG_DIGITS = re.compile(r"\d(?:[\s-]?\d){7,}")  # 8+ digits: account, card, phone numbers


def last4(number: str) -> str:
    digits = re.sub(r"\D", "", number)
    return digits[-4:]


def mask_number(number: str) -> str:
    """'2123456789014521' -> 'XXXX4521'."""
    return "XXXX" + last4(number)


def redact(text: str) -> str:
    """Remove secrets and long numbers from free text before it is stored or sent to a model.

    Digits said as words ("four four five five six six", "chaar chaar paanch…") are turned into
    digits first, so a spoken OTP is redacted just like a typed one."""
    text = normalize_spoken_digits(text)
    text = _SECRET_NEAR_DIGITS.sub(lambda m: m.group(1) + " [REDACTED]", text)
    return _LONG_DIGITS.sub(lambda m: "[NUMBER-" + last4(m.group(0)) + "]", text)


def contains_secret_request(text: str) -> bool:
    """True if a reply asks the caller to say a secret aloud. Used as an output guard."""
    t = text.lower()
    return bool(re.search(_SECRET_WORDS, t)) and bool(
        re.search(r"(tell|say|share|bata|boliye|batayein|बताइए|बोलिए|share karein)", t)
    )
