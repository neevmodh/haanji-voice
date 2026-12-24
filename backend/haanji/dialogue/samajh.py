"""HaanJi Samajh: a small intent model of our own, for sentences the rules do not understand.

It runs on this server in under a millisecond or so, needs no provider and has no daily limit. It only proposes an intent:
the Policy Gate, the caller's own yes and the fixed reply texts decide everything else, exactly as for any other
understanding step. When it is not sure it says nothing, and the next step (a hosted model, or asking the caller) runs.

How it reads five languages with little data: every word is also turned into one shared sound form, so "card", "कार्ड" and
"કાર્ડ" become the same thing and what is learned in one language helps the others. The features are words, word pairs and
short letter groups of that form, hashed into a fixed table. The model is a linear classifier trained offline by
`scripts/train_samajh.py`; this file only adds up small numbers, so there is nothing to install.

HAANJI_SAMAJH=1 turns it on.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import os
import re
import time
import unicodedata
import zlib
from array import array
from functools import lru_cache
from pathlib import Path

from haanji.gate.masking import redact

from .llm_nlu import ALL_INTENTS, Context, Understanding, allowed_intents
from .nlu import Parse, detect_language, extract_slots, parse

MODEL = Path(__file__).resolve().parents[3] / "data" / "nlu" / "samajh.json.gz"
BITS = 13
SIZE = 1 << BITS
FRAUD_DOUBT = 0.08       # a missed fraud report costs the most: with this much doubt, something else has to decide
# "someone ..." did something: possibly fraud, whatever else the sentence looks like
_SOMEONE = re.compile(r"\b(some\s?one|somebody|stranger|unknown person|kisi\s?ne|kisine|koi ne|kuni(tari)?|koni(tari)?|koie)\b|"
                      r"किसी\s?ने|(कोणी|कुणी|कोणि|कुणि)|કોઈએ|કોઇએ", re.I)

_CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
                 "k kh g gh n ch chh j jh n t th d dh n t th d dh n p f b bh m y r l v sh sh s h l".split()))
_VOWEL = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "e", "ओ": "o", "औ": "o",
          "ऑ": "o", "ऍ": "e", "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "e", "ो": "o",
          "ौ": "o", "ॉ": "o", "ॅ": "e", "ं": "n", "ँ": "n", "ः": "h"}


def _roman(ch: str) -> str:
    o = ord(ch)
    if 0x0A80 <= o <= 0x0AFF:          # the Gujarati block is laid out like Devanagari
        ch = chr(o - 0x180)
    return _CONS.get(ch) or _VOWEL.get(ch) or ("" if ord(ch) > 0x7F else ch)


@lru_cache(maxsize=4096)
def sound(word: str) -> str:
    """One spelling for the same word in Roman, Devanagari or Gujarati script: a rough sound form without "a"."""
    w = "".join(_roman(c) for c in unicodedata.normalize("NFC", word.lower()).replace("\u093c", "").replace("\u0abc", ""))
    w = re.sub(r"c(?=[eiy])", "s", w)
    w = re.sub(r"c(?!h)", "k", w).replace("ph", "f").replace("w", "v").replace("z", "j").replace("q", "k").replace("x", "ks")
    w = w.replace("ee", "i").replace("oo", "u").replace("ai", "e").replace("au", "o")
    w = re.sub(r"(.)\1+", r"\1", w)
    return w.replace("a", "") or "a"


def features(text: str) -> dict[int, float]:
    """Hashed features of a sentence, scaled to length 1."""
    words = re.findall(r"[^\W\d_](?:[^\W\d_]|[\u0900-\u0903\u093a-\u094f\u0a81-\u0a83\u0abc-\u0acd'])*", text.lower())
    sounds = [sound(w) for w in words]
    grams = [f"w:{w}" for w in words] + [f"s:{s}" for s in sounds]
    grams += [f"b:{a} {b}" for a, b in zip(sounds, sounds[1:])]
    for s in sounds:
        p = f"<{s}>"
        grams += [f"c:{p[i:i + n]}" for n in (3, 4) for i in range(len(p) - n + 1)]
    out: dict[int, float] = {}
    for g in grams:
        k = zlib.crc32(g.encode()) & (SIZE - 1)
        out[k] = out.get(k, 0.0) + (0.5 if g[0] == "c" else 1.0)
    norm = math.sqrt(sum(v * v for v in out.values())) or 1.0
    return {k: v / norm for k, v in out.items()}


class Samajh:
    """Same interface as the hosted model, so the engine treats both alike."""

    model = "haanji-samajh"
    last_tokens = 0

    def __init__(self, path: Path = MODEL):
        doc = json.loads(gzip.decompress(path.read_bytes()))
        if doc["size"] != SIZE:
            raise ValueError("the Samajh model was trained with other features; run scripts/train_samajh.py")
        self.labels: list[str] = doc["labels"]
        if not set(self.labels) <= set(ALL_INTENTS):
            raise ValueError("the Samajh model knows an intent the engine does not")
        self.bias, self.scale, self.threshold = doc["bias"], doc["scale"], doc["threshold"]
        self.weights = array("b", base64.b64decode(doc["weights"]))
        self.enabled = True

    def scores(self, text: str) -> list[tuple[str, float]]:
        """Every intent with its probability, best first."""
        n, z = len(self.labels), list(self.bias)
        for k, v in features(text).items():
            row = k * n
            for j in range(n):
                z[j] += v * self.weights[row + j] * self.scale
        top = max(z)
        e = [math.exp(x - top) for x in z]
        total = sum(e)
        return sorted(((label, x / total) for label, x in zip(self.labels, e)), key=lambda t: -t[1])

    def __call__(self, text: str) -> Parse | None:
        u = self.understand(text, None)
        return u.parse if u else None

    def understand(self, text: str, ctx: Context | None = None) -> Understanding | None:
        """Its best guess when it is sure enough and the guess makes sense at this step of the call, else None.
        Sentences the rules read are not its job: there a hosted model looks for corrections and second requests."""
        t0 = time.perf_counter()
        if parse(text).intent != "unknown":
            return None
        ranked = self.scores(redact(text))
        intent, p = ranked[0]
        if p < self.threshold or intent == "unknown" or intent not in allowed_intents(ctx):
            return None
        if intent != "fraud_report" and (dict(ranked).get("fraud_report", 0.0) >= FRAUD_DOUBT or _SOMEONE.search(text)):
            return None
        found = Parse(intent, extract_slots(text), p, detect_language(text))
        return Understanding(found, p, False, None, self.model, round((time.perf_counter() - t0) * 1000, 2))


@lru_cache(maxsize=1)
def load() -> Samajh | None:
    """The model, if it is switched on. A missing or broken file means no model, never a failed call."""
    if os.environ.get("HAANJI_SAMAJH") != "1":
        return None
    try:
        return Samajh()
    except (OSError, ValueError, KeyError) as err:
        print(f"[samajh] not loaded: {type(err).__name__}: {err}")
        return None
