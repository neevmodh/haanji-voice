"""Masking and redaction.

Full account or card numbers are never spoken, shown to the language model or logged.
Only the last four digits leave the Policy Gate.

Indian identifiers (PAN, Aadhaar, voter ID, passport, UPI ID, email) are replaced with typed placeholders such as
[PAN] or [AADHAAR-xx23]. The patterns follow the India recognizers of Microsoft Presidio (MIT licence:
IN_PAN, IN_AADHAAR, IN_VOTER, IN_PASSPORT), ported as plain regular expressions with the Verhoeff checksum instead of
the package, which would pull spaCy and its models into a serverless deploy.
"""
from __future__ import annotations

import re

from haanji.lang.digits import normalize_spoken_digits

_SECRET_WORDS = r"(otp|pin|cvv|password|passcode|mpin|ओटीपी|पिन|पासवर्ड)"
# a secret word followed (within a few tokens) by digits
_SECRET_NEAR_DIGITS = re.compile(_SECRET_WORDS + r"[^0-9]{0,20}(\d[\d\s-]{2,})", re.IGNORECASE)
_LONG_DIGITS = re.compile(r"\d(?:[\s-]?\d){7,}")  # 8+ digits: account, card, phone numbers

# ------------------------------------------------------------------ Indian identifiers
_EDGE_L, _EDGE_R = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])"
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![\w-])")
_UPI = re.compile(r"(?<![\w.@-])[\w.-]{2,}@[A-Za-z][A-Za-z0-9]{1,}(?![\w@-])")
_PAN = re.compile(_EDGE_L + r"[A-Za-z]{5}[\s-]?[0-9]{4}[\s-]?[A-Za-z]" + _EDGE_R)
_VOTER = re.compile(_EDGE_L + r"[A-Za-z]{3}[0-9]{7}" + _EDGE_R)
_PASSPORT = re.compile(_EDGE_L + r"[A-Za-z][0-9]{7}" + _EDGE_R)
_PASSPORT_CONTEXT = re.compile(r"passport|पासपोर्ट|પાસપોર્ટ", re.IGNORECASE)
# 12 digits, first 2-9, as 12 / 4-4-4 grouped. Not inside a longer run of digits (a 16-digit card number).
_AADHAAR = re.compile(r"(?<!\d)(?<!\d[\s-])[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?![\s-]?\d)")

_VD = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
       [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
       [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
       [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_VP = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
       [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
       [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_VINV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_valid(number: str) -> bool:
    """The Verhoeff checksum Aadhaar numbers end with. Catches every single-digit error and adjacent swap."""
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


def verhoeff_check_digit(prefix: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(prefix)):
        c = _VD[c][_VP[(i + 1) % 8][int(ch)]]
    return str(_VINV[c])


# Letter names callers spell identifiers with, in Devanagari ("ए बी सी ...")
_LETTER_NAMES = {"ए": "A", "बी": "B", "सी": "C", "डी": "D", "ई": "E", "एफ": "F", "जी": "G", "एच": "H", "आई": "I",
                 "जे": "J", "के": "K", "एल": "L", "एम": "M", "एन": "N", "ओ": "O", "पी": "P", "क्यू": "Q", "आर": "R",
                 "एस": "S", "टी": "T", "यू": "U", "वी": "V", "डब्ल्यू": "W", "डब्लू": "W", "एक्स": "X", "वाई": "Y",
                 "जेड": "Z", "ज़ेड": "Z"}
_JOINABLE = [_PAN, _VOTER, _PASSPORT]


def _letter_or_digits(tok: str) -> str | None:
    t = tok.strip(",.;:-")
    if len(t) == 1 and t.isascii() and t.isalpha():
        return t.upper()
    if t in _LETTER_NAMES:
        return _LETTER_NAMES[t]
    if t.isascii() and t.isdigit():
        return t
    return None


def _join_spelled(text: str) -> str:
    """"A B C D E 1234 F" and "ए बी सी डी ई 1234 एफ" -> "ABCDE1234F", but only where the joined run is an identifier."""
    toks = re.split(r"(\s+)", text)
    words = [i for i, t in enumerate(toks) if t and not t.isspace()]
    out, i = list(toks), 0
    while i < len(words):
        j, pieces = i, []
        while j < len(words) and len(pieces) < 30:
            piece = _letter_or_digits(toks[words[j]])
            if piece is None:
                break
            pieces.append(piece)
            j += 1
        done = False
        for end in range(len(pieces), 1, -1):               # longest identifier-shaped slice first
            joined = "".join(pieces[:end])
            if any(p.fullmatch(joined) for p in _JOINABLE):
                out[words[i]] = joined
                for k in range(words[i] + 1, words[i + end - 1] + 1):
                    out[k] = ""
                i += end
                done = True
                break
        if not done:
            i += 1
    return "".join(out)


_UPI_HANDLES = r"(?:okaxis|oksbi|okhdfcbank|okicici|ybl|paytm|ibl|axl|apl|upi|aubank|axisbank|sbi|icici|hdfcbank)"
_SPOKEN_AT_RATE = re.compile(
    r"\b([A-Za-z0-9_]+(?:\s+(?:dot|underscore|dash)\s+[A-Za-z0-9_]+)*)\s+(?:at\s+the\s+rate(?:\s+of)?|at-the-rate|एट\s+द\s+रेट)"
    r"\s+(" + _UPI_HANDLES + r"|[A-Za-z0-9]+(?:\s+dot\s+[A-Za-z0-9]+)+)\b", re.IGNORECASE)
_SPOKEN_AT_HANDLE = re.compile(
    r"\b([A-Za-z0-9_]+(?:\s+(?:dot|underscore|dash)\s+[A-Za-z0-9_]+)*)\s+at\s+(" + _UPI_HANDLES + r")\b", re.IGNORECASE)


def _spoken_address(text: str) -> str:
    """"ramesh dot k at the rate okaxis" -> "ramesh.k@okaxis"."""
    def fix(part: str) -> str:
        return re.sub(r"\s+dot\s+", ".", re.sub(r"\s+underscore\s+", "_", re.sub(r"\s+dash\s+", "-", part, flags=re.I),
                                              flags=re.I), flags=re.I)
    text = _SPOKEN_AT_RATE.sub(lambda m: fix(m.group(1)) + "@" + fix(m.group(2)), text)
    return _SPOKEN_AT_HANDLE.sub(lambda m: fix(m.group(1)) + "@" + m.group(2), text)


def _scan(text: str) -> tuple[str, set[str]]:
    """Redact; also report which kinds of Indian identifier were found."""
    kinds: set[str] = set()
    text = normalize_spoken_digits(text)
    text = _join_spelled(text)
    text = _spoken_address(text)
    text = _SECRET_NEAR_DIGITS.sub(lambda m: m.group(1) + " [REDACTED]", text)

    def tag(kind: str, label: str):
        def sub(m):
            kinds.add(kind)
            return label
        return sub

    text = _EMAIL.sub(tag("email", "[EMAIL]"), text)
    text = _UPI.sub(tag("upi", "[UPI]"), text)
    text = _PAN.sub(tag("pan", "[PAN]"), text)

    def aadhaar(m):
        digits = re.sub(r"\D", "", m.group(0))
        if verhoeff_valid(digits):
            kinds.add("aadhaar")
            return f"[AADHAAR-xx{digits[-2:]}]"
        return m.group(0)                      # fails the checksum: the generic long-number rule masks it below
    text = _AADHAAR.sub(aadhaar, text)
    text = _VOTER.sub(tag("voter", "[VOTER-ID]"), text)

    def passport(m):
        window = m.string[max(0, m.start() - 40): m.end() + 40]
        if _PASSPORT_CONTEXT.search(window):
            kinds.add("passport")
            return "[PASSPORT]"
        return m.group(0)
    text = _PASSPORT.sub(passport, text)
    return _LONG_DIGITS.sub(lambda m: "[NUMBER-" + last4(m.group(0)) + "]", text), kinds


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
    return _scan(text)[0]


def id_kinds(text: str) -> set[str]:
    """Which Indian identifiers the text contains: pan, aadhaar, voter, passport, upi, email. Used to tell the caller
    that HaanJi does not need the number. An Aadhaar-shaped number that fails the checksum is not reported."""
    return _scan(text)[1]


def contains_secret_request(text: str) -> bool:
    """True if a reply asks the caller to say a secret aloud. Used as an output guard."""
    t = text.lower()
    return bool(re.search(_SECRET_WORDS, t)) and bool(
        re.search(r"(tell|say|share|bata|boliye|batayein|बताइए|बोलिए|share karein)", t)
    )
