"""HaanJi-Bench, real voices: people read the lines of bench/voice_lines.yaml aloud, and this scores what HaanJi made of them.

`haanji record` opens a page on this computer that shows each line and saves the recordings under data/private/ (never
committed). `haanji bench-voices` sends them through the same hearing code as a call and then through the whole engine.
A line passes when the engine understood it: the right request, the right approved card, or the right digits.
`--text` scores the written lines alone, with no recordings and no network: what remains wrong there is not a hearing problem.
"""
from __future__ import annotations

import re
import statistics
import unicodedata
from pathlib import Path

import yaml

from haanji.lang.roman import spoken_language
from haanji.lang.digits import normalize_spoken_digits

ROOT = Path(__file__).resolve().parents[2]
LINES = ROOT / "bench" / "voice_lines.yaml"
FOLDER = ROOT / "data" / "private" / "recordings" / "voices"
TYPES = {".webm": "audio/webm", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}
# "thanks" also ends a call politely, and a loan question may be answered from a card
SAME = {"goodbye": {"goodbye", "thanks"}}


def lines(path: Path = LINES) -> dict[str, list[tuple[str, str]]]:
    return {lang: [(t, w) for t, w in rows] for lang, rows in yaml.safe_load(path.read_text(encoding="utf-8"))["lines"].items()}


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", normalize_spoken_digits(text).lower())
    return re.sub(r"[^\w\u0900-\u0dff\s]", " ", text).split()


def word_errors(said: str, heard: str) -> tuple[int, int]:
    """(wrong, missing or extra words, words said)."""
    a, b = _words(said), _words(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1], len(a)


def understood(rt, mobile: str, heard: str, want: str, lang_hint: str | None = None) -> tuple[bool, str]:
    kind, value = want.split(":", 1)
    if kind == "digits":
        got = re.sub(r"\D", "", normalize_spoken_digits(heard))
        return got == value, got or "none"
    e = rt.new_call(mobile)
    e.greet()
    r = e.handle(heard, lang_hint=lang_hint)
    if kind == "kb":
        return r.card == value, r.card or f"no card ({r.move.lower()})"
    asked = [ev["payload"].get("intent") for ev in rt.ledger.events(e.s.call_id) if ev["event"] == "turn"]
    got = next((i for i in reversed(asked) if i), "unknown")
    return got in SAME.get(value, {value}), got


def _runtime():
    from haanji.runtime import Runtime
    rt = Runtime.create(":memory:")
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and v.get("credit_card"))
    return rt, c["mobile"]


def score_text(rt=None, mobile: str | None = None) -> dict:
    if rt is None:
        rt, mobile = _runtime()
    known = {c["id"] for c in rt.kb.cards}
    rows = []
    for lang, items in lines().items():
        for n, (text, want) in enumerate(items, 1):
            if want.startswith("kb:") and want[3:] not in known:
                continue
            ok, got = understood(rt, mobile, text, want)
            rows.append({"lang": lang, "n": n, "said": text, "want": want, "got": got, "ok": ok})
    return _add_up(rows)


def score_recordings(folder: Path = FOLDER, voice=None, rt=None, mobile: str | None = None) -> dict:
    """Files are <speaker>/<language>-<line number>.<webm|wav|…>. The language is detected, not told, as on a first turn."""
    from concurrent.futures import ThreadPoolExecutor

    from haanji.voice.sarvam import SarvamVoice, hear
    voice = voice or SarvamVoice()
    if rt is None:
        rt, mobile = _runtime()
    script, jobs = lines(), []
    for f in sorted(p for p in Path(folder).glob("*/*") if p.suffix in TYPES):
        m = re.fullmatch(r"([a-z]+)-(\d+)", f.stem)
        if m and m[1] in script and 1 <= int(m[2]) <= len(script[m[1]]):
            jobs.append((f, m[1], int(m[2]), *script[m[1]][int(m[2]) - 1]))
    with ThreadPoolExecutor(4) as pool:
        heard = list(pool.map(lambda j: hear(voice, j[0].read_bytes(), j[0].name, TYPES[j[0].suffix]), jobs))
    rows = []
    for (f, lang, n, said, want), (stt, hint) in zip(jobs, heard):
        got_lang = hint or spoken_language(stt.transcript, "hinglish")
        ok, got = understood(rt, mobile, stt.transcript, want, hint)
        wrong, total = word_errors(said, stt.transcript)
        rows.append({"lang": lang, "n": n, "speaker": f.parent.name, "said": said, "heard": stt.transcript, "want": want,
                     "got": got, "ok": ok, "lang_heard": got_lang, "lang_ok": _same_language(lang, got_lang),
                     "wrong_words": wrong, "words": total, "stt_ms": round(stt.ms)})
    return _add_up(rows)


def _same_language(said: str, heard: str | None) -> bool:
    return said == heard or {said, heard} <= {"hi", "hinglish", None} or (said == "hinglish" and heard == "en")


def _add_up(rows: list[dict]) -> dict:
    by = {}
    for lang in dict.fromkeys(r["lang"] for r in rows):
        rs = [r for r in rows if r["lang"] == lang]
        by[lang] = {"n": len(rs), "understood": sum(r["ok"] for r in rs)}
        if "heard" in rs[0]:
            by[lang] |= {"language_right": sum(r["lang_ok"] for r in rs), "stt_ms_p50": statistics.median(r["stt_ms"] for r in rs),
                         "word_error_pct": round(100 * sum(r["wrong_words"] for r in rs) / max(1, sum(r["words"] for r in rs)), 1)}
    return {"n": len(rows), "understood": sum(r["ok"] for r in rows), "by_language": by, "rows": rows}


def report(res: dict) -> str:
    """No recording and no speaker's name goes in the report, only counts and the lines that failed."""
    people = len({r["speaker"] for r in res["rows"]})
    out = ["# HaanJi-Bench: real voices", "",
           f"{people} {'person' if people == 1 else 'people'} read lines from `bench/voice_lines.yaml` aloud, {res['n']} recordings in all. "
           "Each was heard by the same speech service as a live call, with the language detected, and answered by the whole engine.", "",
           "| Language | Recordings | Understood | Language detected | Wrong words | Speech-to-text p50 |", "|---|---|---|---|---|---|"]
    for lang, b in res["by_language"].items():
        out.append(f"| {lang} | {b['n']} | {b['understood']} | {b['language_right']} | {b['word_error_pct']}% | {b['stt_ms_p50']:.0f} ms |")
    out += ["", "## Not understood", ""]
    out += [f"- [{r['lang']}] said \"{r['said']}\", heard \"{r['heard']}\", took it as `{r['got']}` (wanted `{r['want']}`)"
            for r in res["rows"] if not r["ok"]] or ["None."]
    out += ["", "## Limits", "", "- The lines are read aloud, so they are clearer than a worried caller on a street.",
            "- \"Wrong words\" counts a different spelling of the same word as wrong, so it looks worse than it sounds.",
            "- Few people; treat a difference of one or two lines as chance.", ""]
    return "\n".join(out)
