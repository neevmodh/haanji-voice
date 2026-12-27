"""What is said on a call, written twice for the screen: in the language's own script, and in Roman letters.

Hindi is heard and answered in Roman letters ("Mera balance batao"), Gujarati and Marathi in their own script. A caller should be
able to read either, so the page shows both. This is for reading only: the rules, the voice and the audit record keep using the
one text they always had. Only letters are rewritten, one word at a time, so an amount, a date or an account ending cannot
change. A word that is not in `data/lang/hinglish_words.yaml` stays as it is."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from haanji.lang import roman
from haanji.lang.registry import script_of

_FILE = Path(__file__).resolve().parents[3] / "data" / "lang" / "hinglish_words.yaml"
_LETTERS = re.compile(r"[A-Za-z]+")
_NATIVE = re.compile(r"[\u0900-\u0963\u0972\u0A80-\u0AE3]+")


# "ki" is two words in Hindi: "card की", but "poochiye कि" after a verb
_THAT = re.compile(r"((?:है|हैं|हूँ|लिए|दीजिए|कीजिए|पूछिए|बताइए|बताओ|बताएगी|देखिए|मतलब) )की(?= )")


@lru_cache(maxsize=1)
def _data() -> tuple[dict, dict, dict, dict]:
    """Hinglish to Devanagari; the same by sound, for other spellings; Devanagari back to Hinglish; and to English."""
    pairs = {k: [p.split("=") for p in v.split()] for k, v in yaml.safe_load(_FILE.read_text(encoding="utf-8")).items()}
    hindi = {r: n.replace("-", " ") for r, n in pairs["hindi"]}
    by_sound: dict[str, set] = {}
    back: dict[str, str] = {}
    english: dict[str, str] = {}
    for r, n in hindi.items():
        by_sound.setdefault(roman._full(r), set()).add(n)
        back.setdefault(n, r)
    for r, n in pairs["spelled"] + pairs["english"]:
        english.setdefault(n, r)
        if len(n) >= 5:
            english.setdefault(roman._full(n), r)              # "बेलेन्स", "बैलेंस": one sound
    return {**dict(pairs["english"]), **hindi}, {k: next(iter(v)) for k, v in by_sound.items() if len(v) == 1 and len(k) >= 4}, back, english


def _english(dev: str) -> str | None:
    english = _data()[3]
    return english.get(dev) or (english.get(roman._full(dev)) if len(dev) >= 5 else None)


# what Gujarati and Marathi add to an English word: "कार्डची", "લોનની"
_ENDINGS = tuple((n, r) for n, r in zip(
    "मध्ये साठी सोबत वरून मांथी नुं नी नो ना ने मां थी चा ची चे च्या ला वर शी त".split(),
    "madhye sathi sobat varun manthi nu ni no na ne ma thi cha chi che chya la var shi t".split()))


def _hindi_word(word: str) -> str:
    known, by_sound, _, _ = _data()
    if len(word) > 1 and not word[1:].islower():               # FD, OTP, UPI, HaanJi
        return word
    return known.get(word.lower()) or by_sound.get(roman._full(word)) or word


# ---------------------------------------------------------------- own script to Roman letters
_CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळऱ", "k kh g gh n ch chh j jh n t th d dh n t th d dh n p f b bh m y r l v sh sh s h l r".split()))
_VOWELS = dict(zip("अआइईउऊएऐओऔऑऍॲऋ", "a aa i i u u e ai o au o a a ru".split()))
_SIGNS = dict(zip("ािीुूेैोौॉॅृ", "aa i i u u e ai o au o a ru".split()))
_NUKTA = {"ज": "z", "फ": "f", "ड": "d", "ढ": "dh", "क": "k", "ख": "kh", "ग": "g"}
_CLUSTER = {"ज्ञ": {"gu": "gn", "mr": "dny", "hi": "gy"}}


def _roman_word(word: str, lang: str) -> str:
    dev = "".join(chr(ord(ch) - 0x180) if "\u0A80" <= ch <= "\u0AFF" else ch for ch in word)
    dev = dev.replace("ज़", "ज़").replace("फ़", "फ़").replace("ड़", "ड़").replace("ढ़", "ढ़").replace("क़", "क़").replace("ख़", "ख़").replace("ग़", "ग़")
    back = _data()[2]
    if lang == "hi" and dev in back:
        return back[dev]
    if whole := _english(dev):
        return whole
    if lang != "hi":
        for end, spelled in _ENDINGS:
            if dev.endswith(end) and len(dev) - len(end) >= 3 and (stem := _english(dev[:-len(end)])):
                return stem + spelled
    dev = dev.replace("ज्ञ", "\ue000")
    parts: list[list[str]] = []                               # [consonants, vowel]; vowel None is the unwritten "a"
    i = 0
    while i < len(dev):
        ch = dev[i]
        nukta = dev[i + 1:i + 2] == "़"
        if ch == "\ue000" or ch in _CONS:
            c = _CLUSTER["ज्ञ"][lang] if ch == "\ue000" else _NUKTA.get(ch, _CONS[ch]) if nukta else _CONS[ch]
            i += 2 if nukta else 1
            after = dev[i:i + 1]
            if after == "्":
                parts.append([c, ""])
                i += 1
            elif after in _SIGNS:
                parts.append([c, _SIGNS[after]])
                i += 1
            else:
                parts.append([c, None])
            continue
        if ch in _VOWELS:
            parts.append(["", _VOWELS[ch]])
        elif ch in "ंँ" and parts:
            nxt = dev[i + 1:i + 2]
            last = parts[-1]
            if last[1] is None:
                last[1] = "a"
            if nxt or ch == "ँ" or lang == "hi":
                last[1] += "m" if nxt and nxt in "पफबभम" else "n"
            elif lang == "gu" and last[1] in ("aa", "a"):
                last[1] = "a"
        i += 1
    # the unwritten "a" is silent at the end, and between two sounded syllables ("करना" karna, "शेवटचे" shevatche)
    for n in range(len(parts) - 1, 0, -1):
        if parts[n][1] is None:
            last = n == len(parts) - 1
            joined = parts[n - 1][1] == ""                    # after a joined consonant it is heard: "मित्र"
            following = not last and parts[n + 1][1] not in (None, "")
            if last:
                parts[n][1] = "a" if joined and parts[n][0] in ("r", "y", "v", "l", "n", "m") else ""
            else:
                parts[n][1] = "" if following and not joined and parts[n - 1][1] != "" and parts[n][0] else "a"
    out = "".join(c + ("a" if v is None else v) for c, v in parts)
    head = 2 if out.startswith("aa") else 0
    if len(re.findall(r"[aeiou]+", out)) > 1:                 # the way people type: "khata", "tamara"; but "vaat", "aapna"
        out = out[:head] + out[head:].replace("aa", "a")
    return out


def two_scripts(text: str, lang: str) -> dict | None:
    """{"native": ..., "roman": ...} for a Hindi, Gujarati or Marathi line; None for English, or when both would read the same."""
    if not text or lang not in ("hinglish", "hi", "gu", "mr"):
        return None
    code = "hi" if lang == "hinglish" else lang
    if script_of(text) == "latin":
        native = _LETTERS.sub(lambda m: _hindi_word(m.group(0)), text) if code == "hi" else roman.to_native(text, code)
        if code == "hi":
            native = _THAT.sub(r"\1कि", native)
            native = re.sub(r"(?<=[\u0900-\u097F])\.(?=\s|$)", "।", native)
        out = {"native": native, "roman": text}
    else:
        back = _NATIVE.sub(lambda m: _roman_word(m.group(0), code), text).replace("।", ".")
        out = {"native": text, "roman": re.sub(r"(^|[.?!]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), back)}
    return {**out, "script": code} if out["native"] != out["roman"] else None


def heard_scripts(text: str, now: str) -> dict | None:
    """The same for a caller's sentence, in the language it was said in; `now` is the language of the call."""
    return two_scripts(text, roman.spoken_language(text, now) or now)


def add_scripts(steps: list[dict]) -> None:
    """Both writings for the caller's and HaanJi's lines in the record of a call."""
    for s in steps:
        if s.get("type") in ("caller", "agent") and s.get("text"):
            lang = s.get("lang") or "en"
            s["both"] = heard_scripts(s["text"], lang) if s["type"] == "caller" else two_scripts(s["text"], lang)
