"""Which of HaanJi's four languages is this sentence in, and Gujarati or Marathi in Roman letters back in its own script.

The speech service writes every language in Roman letters until it is sure ("Maru balance ketlu che?"), and its language label
stays on the previous sentence's language: on 27 December 2026 a caller went from English to Gujarati to Marathi and was
answered in English each time. The words themselves arrive well, so they decide, one sentence at a time.

`spoken_language` counts words that only one language uses. `to_native` looks each word up by its sound among the words of
HaanJi's own Gujarati and Marathi lines (`data/lang/roman_words.yaml`), so the understanding rules read what they were
written for. No model and no network: it takes well under a millisecond."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import yaml

from haanji.lang.registry import detect_indic, script_of

_FILE = Path(__file__).resolve().parents[3] / "data" / "lang" / "roman_words.yaml"


@lru_cache(maxsize=1)
def _data() -> dict:
    d = yaml.safe_load(_FILE.read_text(encoding="utf-8"))
    return {"only": {k: frozenset(str(v).split()) for k, v in d["only"].items()},
            "loan": {k: {w: n for w, n in (p.split("=") for p in v.split())} for k, v in d["loan"].items()},
            "words": {k: tuple(str(v).split()) for k, v in d["words"].items()}}


_NUMBERS = frozenset("""zero shunya shoony ek one be do don two tran teen tin three char chaar four paanch panch paach pach five chh chha chhe che chah
    saha six sat saat seven aath ath eight nav nau nine das dus ten""".split())


_AS_SAID = frozenset("yes yeah no nope ok okay haan han haa ji nahi nahin cancel stop agent hello hi bye".split())    # read by the rules as they are


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def spoken_language(text: str, now: str) -> str | None:
    """"en", "hinglish", "hi", "gu" or "mr"; None when the words do not say, and the call stays in the language it is in."""
    if script_of(text) != "latin":
        found = detect_indic(text)
        return now if found == "hi" and now == "mr" and len(text.split()) <= 2 else found      # "हो", "ठीक आहे": one script, two languages
    words = _words(text)
    if all(w in _NUMBERS for w in words):                      # "ek paanch chhe": digits belong to no language
        return None
    n = {lang: sum(w in only for w in words) for lang, only in _data()["only"].items()}
    best = max(n, key=n.get)
    if not n[best]:
        return None
    if list(n.values()).count(n[best]) > 1:                   # "mera account, please": as many of each
        tied = [lang for lang in n if n[lang] == n[best]]
        regional = [lang for lang in tied if lang in ("gu", "mr")]
        if len(regional) == 1:                                 # "gaya" is said in Gujarati too, "maru" is not said in Hindi
            return regional[0]
        return now if now in tied else "hinglish" if "hinglish" in tied else None
    return best


# ---------------------------------------------------------------- sound keys
_ROMAN = [("chh", "c"), ("ch", "c"), ("sh", "s"), ("th", "t"), ("dh", "d"), ("ph", "f"), ("bh", "b"), ("kh", "K"), ("gh", "g"),
          ("jh", "j"), ("zh", "j"), ("z", "j"), ("w", "v"), ("q", "k"), ("x", "ks"), ("ck", "k"), ("ee", "i"), ("ii", "i"),
          ("oo", "u"), ("uu", "u"), ("ai", "e"), ("au", "o"), ("ou", "o"), ("aa", "a")]
_CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ", "kKggnccjjnttddnttddnpfbbmyrlvssshl"))
_VOWEL = dict(zip("अआइईउऊएऐओऔऑऍाििीुूेैोौॉॅृ", "aaiiuueeooooaiiiuueeooooei"))
_VOWEL.update({"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "e", "ओ": "o", "औ": "o", "ऑ": "o", "ऍ": "e",
               "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "e", "ो": "o", "ौ": "o", "ॉ": "o", "ॅ": "e", "ृ": "ru"})


def _full(word: str) -> str:
    """The sound of a word, with its "a"s, whichever script it is in."""
    if script_of(word) == "latin":
        w = re.sub(r"[^a-z]", "", word.lower())
        for a, b in _ROMAN:
            w = w.replace(a, b)
    else:
        out = []
        chars = [chr(ord(ch) - 0x180) if "\u0A80" <= ch <= "\u0AFF" else ch for ch in word]     # the two scripts are laid out alike
        for i, ch in enumerate(chars):
            after = chars[i + 1] if i + 1 < len(chars) else ""
            if ch in _CONS:
                out.append(_CONS[ch] + ("a" if after and (after in _CONS or after in "ंँ") else ""))
            elif ch in _VOWEL:
                out.append(_VOWEL[ch])
            elif ch in "ंँ":
                out.append("N")
        w = "".join(out).replace("ai", "e").replace("au", "o")
        w = re.sub(r"N$", "", w).replace("N", "n")
    return re.sub(r"(.)\1+", r"\1", w.replace("iy", "i"))          # "joiye" and "joie" are one word


def _key(word: str) -> str:
    full = _full(word)
    return full[:1] + full[1:].replace("a", "")


def _loose(word: str) -> str:
    """"ketlu"/"kitlu", "khatu"/"khata", "mazhe"/"majha": the vowels and breaths people and machines write differently."""
    k = _key(word).replace("K", "k")
    return (k[:1] + re.sub(r"[aeiouhy]", "", k[1:])) or k


@lru_cache(maxsize=2)
def _index(lang: str) -> tuple[dict, dict]:
    exact: dict[str, list[str]] = {}
    loose: dict[str, list[str]] = {}
    for w in _data()["words"][lang]:
        exact.setdefault(_key(w), []).append(w)
        loose.setdefault(_loose(w), []).append(w)
    return exact, loose


_ENDINGS = {"gu": (("mathi", "માંથી"), ("nu", "નું"), ("ni", "ની"), ("no", "નો"), ("na", "ના"), ("ne", "ને"), ("ma", "માં")),
            "mr": (("shi", "शी"), ("var", "वर"), ("cha", "चा"), ("chi", "ची"), ("che", "चे"), ("la", "ला"))}


def _native(word: str, lang: str) -> str:
    loan = _data()["loan"][lang]
    if word.lower() in loan:
        return loan[word.lower()]
    exact, loose = _index(lang)
    mine = _full(word)
    near = lambda w: SequenceMatcher(None, mine, _full(w)).ratio()          # noqa: E731
    if found := exact.get(_key(word)):
        return max(found, key=near)
    if len(_loose(word)) >= 2 and (found := loose.get(_loose(word))):
        best = max(found, key=near)
        if near(best) >= 0.66:
            return best
    for end, native in _ENDINGS[lang]:                         # "cardnu", "lakhni", "agentshi": the word and its ending
        stem = word[:-len(end)]
        if word.lower().endswith(end) and len(stem) >= 2 and (whole := loan.get(stem.lower()) or next(iter(exact.get(_key(stem), [])), None)):
            return whole + native
    return word


def to_native(text: str, lang: str) -> str:
    """Roman Gujarati ("gu") or Marathi ("mr") in its own script. Words that are not known stay as they are."""
    if lang not in ("gu", "mr") or script_of(text) != "latin" or all(w in _NUMBERS | _AS_SAID for w in _words(text)):
        return text
    return re.sub(r"[A-Za-z']+", lambda m: _native(m.group(0), lang), text)
