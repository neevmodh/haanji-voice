"""Is a partial transcript a real interruption?

While HaanJi speaks, the speech model reports what it hears. Three things it hears must not cut HaanJi off:
the caller's "haan", "hmm" and "ji" (they mean "go on"), noise, and HaanJi's own voice coming back through
the caller's speaker. Words like "nahi" and "ruko" always do. The word lists are data
(`data/lang/backchannels.yaml`), not code. Nothing here decides what the bank may say or do.
"""
from __future__ import annotations

import re
import string
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import yaml

RULES = Path(__file__).resolve().parents[3] / "data" / "lang" / "backchannels.yaml"
ECHO_RATIO = 0.7        # a partial this similar to what HaanJi is saying is its own voice
ECHO_MIN_WORDS = 3      # shorter partials can't be told from the caller repeating a word HaanJi said
_TRIM = string.punctuation.replace("-", "") + "।॥…“”‘’"


def _fold(word: str) -> str:
    """Lower-case, no punctuation, chandrabindu = anusvara, and "hmmmm" = "hmm"."""
    w = word.lower().strip(_TRIM).replace("ँ", "ं")
    return re.sub(r"(.)\1{2,}", r"\1\1", w)


def _words(text: str) -> list[str]:
    return [w for w in (_fold(x) for x in text.split()) if w]


@lru_cache(maxsize=1)
def _rules() -> tuple[frozenset[str], frozenset[str]]:
    doc = yaml.safe_load(RULES.read_text(encoding="utf-8"))

    def flat(kind: str) -> frozenset[str]:
        flat_words = [w for words in doc[kind].values() for w in words]
        bad = [w for w in flat_words if not isinstance(w, str)]
        if bad:    # a bare yes/no/on/off in YAML is a boolean: refuse rather than silently lose the word
            raise ValueError(f"backchannels.yaml: quote these entries: {bad}")
        return frozenset(_fold(w) for w in flat_words)
    return flat("backchannel"), flat("negative")


def is_echo(partial_words: list[str], spoken: str) -> bool:
    """True when the partial is (nearly) a stretch of the sentences HaanJi is speaking."""
    n = len(partial_words)
    if n < ECHO_MIN_WORDS:
        return False
    said, mine = _words(spoken), " ".join(partial_words)
    for size in {max(1, n - 1), n, n + 1}:
        for i in range(0, max(1, len(said) - size + 1)):
            window = " ".join(said[i:i + size])
            if SequenceMatcher(None, mine, window).ratio() >= ECHO_RATIO:
                return True
    return False


def classify(partial: str, spoken: str = "", min_words: int = 1) -> str:
    """"interrupt", "backchannel" (a listening sound or too few words), "echo" or "noise".

    `spoken` is what HaanJi is saying now. `min_words` is how many real words an interruption needs:
    1 in the browser, 2 on a noisy phone line. Negative words always interrupt."""
    words = _words(partial)
    if sum(len(w) for w in words) < 2:
        return "noise"
    back, negative = _rules()
    if is_echo(words, spoken):
        return "echo"
    if any(w in negative for w in words):
        return "interrupt"
    content = [w for w in words if w not in back]
    return "interrupt" if len(content) >= min_words and content else "backchannel"


def is_interruption(partial: str, spoken: str = "", min_words: int = 1) -> bool:
    return classify(partial, spoken, min_words) == "interrupt"
