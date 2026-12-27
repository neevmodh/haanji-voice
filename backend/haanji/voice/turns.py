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


_HESITATION = re.compile(r"(h+m+|m+h*m*|u+h+m*|u+m+|a+h+|e+r+m*|हं|हम्+म?|હં|હમ્+મ?)")


def is_hesitation(text: str) -> bool:
    """Only "hmm", "uh", "umm": the caller is thinking. It is not a request and not an answer."""
    words = [w.lower().strip(_TRIM) for w in text.split()]
    words = [w for w in words if w]
    return bool(words) and all(_HESITATION.fullmatch(w) for w in words)


def is_interruption(partial: str, spoken: str = "", min_words: int = 1) -> bool:
    return classify(partial, spoken, min_words) == "interrupt"


# ---------------------------------------------------------------- is the caller done?
# A final transcript that ends on a connector or a half-finished phrase is probably not the end of the turn: the caller
# paused to think. Words are data-like and short; a missed word only means no hold, never a wrong answer.
HOLD_S = 0.6            # wait this long for another final
HOLD_DIGITS_S = 0.8     # longer while the caller reads out digits
_CONNECTORS = frozenset(_fold(w) for w in (
    "aur", "ki", "ka", "ke", "ko", "to", "toh", "matlab", "ya", "mera", "meri", "mere", "jo", "se", "me", "mein", "par",
    "and", "or", "my", "the", "a", "an", "of", "to", "for", "with", "that", "which", "but", "so", "i", "want", "wanted",
    "और", "कि", "का", "की", "के", "को", "तो", "मतलब", "या", "मेरा", "मेरी", "मेरे", "जो", "से", "में", "पर",
    "liye", "lie", "baare", "bare", "for", "लिए", "बारे", "માટે", "साठी", "विषयी",
    "અને", "કે", "નો", "ની", "ના", "તો", "અથવા", "મારું", "મારો", "मी", "आणि", "किंवा", "माझा", "माझी"))
_OPENERS = frozenset(_fold(w) for w in ("mera", "meri", "mere", "my", "the", "मेरा", "मेरी", "मेरे", "મારું", "મારો", "माझा", "माझी"))
_DANGLING = re.compile(r"(,|…|\.\.\.|-)\s*$")


# "mujhe gold loan ki details ...", "jo FD maine karayi thi ...", "main yeh poochna chahta tha ...": the verb, or the half that
# answers "jo", has not come yet. A complete sentence of the same kind ends in one of the words of _ENDS.
_WANTS = re.compile(r"^(mujhe|muje|मुझे|मुझको|मला|મને)\s")
_ENDS = re.compile(r"(chahiye|chaiye|batao|bataiye|bata do|\bdo|dijiye|dikhao|\bhai|\bhain|\bhoon|\bhu|karo|karna|\bkar do|sakt[aei]|\bnahi|pata|चाहिए|बताओ|बताइए|दो|दीजिए|है|हैं|हूँ|करो|करना|नहीं|पता|सांगा|द्या|आहे|हवं|हवे|पाहिजे|करा|नको|જોઈએ|છે|આપો|જણાવો|કહો|કરો|નથી)\W*$")
_RELATIVE = re.compile(r"^(jo|जो|जी|જે)\s(?!.*(\b(woh?|vo|use|usko|uska|uski|usme\w*|unhe)\b|वो|वह|उसे|उसको|उसक|ती\s|तो\s|ते\s|તે|એને))")
_IF = re.compile(r"^(agar|if|अगर|जर|જો)\s(?!.*(,|\b(toh?|then|kya|what)\b|तो\s|क्या|तर\s|काय|તો\s|શું))")
_ABOUT_TO_ASK = re.compile(r"(\b(poochna|puchna|poochhna|jaanna|janna|kehna) (chah\w*|tha|thi)( (tha|thi|hoon|hu))?|(पूछना|जानना|कहना) (चाह\S*|था|थी)( (था|थी|हूँ))?|\bi (want|wanted) to (know|ask)( about)?|\bcan you tell me (how much|when|what|which|if)|\b(turn|switch) (on|off))\W*$")
_JUST_OPENED = re.compile(r"^(mera|meri|mere|my|the|मेरा|मेरी|मेरे|माझा|माझी|माझं|મારું|મારો|મારી)( \S+){1,2}$")
_HAS_VERB = re.compile(r"(batao|bata|band|block|karo|hai|kho|gum|lost|is|stolen|chori|बताओ|बंद|ब्लॉक|है|खो|गुम|चोरी|सांगा|हरवल|बंद|आहे|જણાવો|બંધ|બ્લોક|ખોવા|છે)")


def is_unfinished(text: str, awaiting_digits: bool = False) -> bool:
    """True if the transcript ends mid-thought: a trailing comma or ellipsis, a connector word, or (while digits are
    being read out) a short run of digits."""
    t = text.strip()
    if not t:
        return False
    if _DANGLING.search(t):
        return True
    words = _words(t)
    if not words:
        return False
    if awaiting_digits and re.fullmatch(r"[\d\s-]+", t) and sum(c.isdigit() for c in t) < 10:
        return True
    low = t.lower()
    if _WANTS.match(low) and not _ENDS.search(low) or _RELATIVE.match(low) or _IF.match(low) or _ABOUT_TO_ASK.search(low):
        return True
    if _JUST_OPENED.match(low) and not _HAS_VERB.search(low):          # "mera savings account": and then?
        return True
    if len(words) <= 2 and words[0] in _OPENERS:      # "mera card", "my card": a possessive and one noun, no verb yet
        return True
    return words[-1] in _CONNECTORS


class TurnModel:
    """Optional audio model that says how likely the caller is to continue (Smart Turn). The default is none."""

    def incomplete_prob(self, pcm16: bytes, sample_rate: int) -> float:
        raise NotImplementedError


def load_smart_turn() -> "TurnModel | None":
    """HAANJI_SMART_TURN=1 turns it on. The ONNX model is not in the repo: HAANJI_SMART_TURN_URL and
    HAANJI_SMART_TURN_SHA256 name it, it is downloaded once and refused unless the checksum matches. Needs onnxruntime."""
    import hashlib
    import os
    if os.environ.get("HAANJI_SMART_TURN") != "1":
        return None
    url, want = os.environ.get("HAANJI_SMART_TURN_URL", ""), os.environ.get("HAANJI_SMART_TURN_SHA256", "")
    if not url or not want:
        raise RuntimeError("HAANJI_SMART_TURN=1 needs HAANJI_SMART_TURN_URL and HAANJI_SMART_TURN_SHA256")
    path = Path(os.environ.get("HAANJI_CACHE", "/tmp")) / "smart_turn.onnx"
    if not path.exists():
        import httpx
        path.write_bytes(httpx.get(url, timeout=30, follow_redirects=True).content)
    if hashlib.sha256(path.read_bytes()).hexdigest() != want.lower():
        path.unlink(missing_ok=True)
        raise RuntimeError("Smart Turn model failed its checksum; refusing to load it")
    try:
        import numpy as np
        import onnxruntime as ort
    except ImportError as err:
        raise RuntimeError("Smart Turn needs the optional onnxruntime and numpy packages") from err
    sess = ort.InferenceSession(str(path))

    class _Onnx(TurnModel):
        def incomplete_prob(self, pcm16: bytes, sample_rate: int) -> float:
            audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
            out = sess.run(None, {sess.get_inputs()[0].name: audio[None, -8 * sample_rate:]})[0]
            return 1.0 - float(np.ravel(out)[0])      # the model reports P(turn complete)
    return _Onnx()
