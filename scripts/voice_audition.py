"""Make a page to choose HaanJi's voice by ear (issue #55).

    uv run python scripts/voice_audition.py            # writes voice-audition.html (not committed: it holds audio)

For each language it plays the same three lines (a greeting, a balance answer with a rupee amount, an OTP instruction) in the
voice configured in data/lang/voices.yaml and in a few other personas of the same language that Sarvam lists. Uses real
Sarvam text-to-speech, so it spends credits: about 3 requests per persona. Needs SARVAM_API_KEY in .env. Nothing here is
a customer's data.
"""
from __future__ import annotations

import base64
import html
import os
import re
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from haanji.lang.registry import sarvam_code  # noqa: E402
from haanji.voice.sarvam import SPEAKERS, SarvamVoice  # noqa: E402

LINES = {
    "en": ["Welcome to AU Bank. I'm HaanJi, an AI assistant. How can I help?",
           "Your savings account ending 0753 has a balance of ₹4,38,249.",
           "I've sent a one-time code to your registered mobile. Please type it on your keypad."],
    "hi": ["AU Bank में आपका स्वागत है। मैं HaanJi हूँ, एक AI असिस्टेंट। बताइए, क्या मदद करूँ?",
           "आपके बचत खाते, जिसके आख़िरी चार अंक 0753 हैं, में ₹4,38,249 हैं।",
           "मैंने आपके रजिस्टर्ड मोबाइल पर एक कोड भेजा है। कृपया उसे कीपैड पर टाइप कीजिए।"],
}
LINES["hinglish"], LINES["mr"], LINES["gu"] = LINES["hi"], LINES["hi"], LINES["hi"]   # rewrite natively before judging mr and gu


def personas(key: str) -> list[str]:
    r = httpx.post("https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": key},
                   json={"text": "hi", "language_code": "hi-IN", "model": "bulbul:v4-flash", "speaker": "zzz"}, timeout=30)
    return sorted(set(re.findall(r"[a-z]+_[a-z]+_[a-z]+", r.text)))


def main(out: str = "voice-audition.html", per_language: int = 4) -> None:
    load_dotenv(".env")
    voice = SarvamVoice()
    if not voice.enabled:
        raise SystemExit("SARVAM_API_KEY is not set (put it in .env).")
    names = personas(voice.key)
    rows = []
    for lang in ("en", "hinglish", "hi", "mr", "gu"):
        tag = "enhi" if lang == "hinglish" else lang
        mine = SPEAKERS[lang]
        others = [n for n in names if n.split("_")[1] == tag and n != mine][:per_language - 1]
        for name in [mine] + others:
            clips = []
            for line in LINES[lang]:
                body = {"text": line, "language_code": sarvam_code(lang), "model": voice.tts_model, "speaker": name,
                        "speech_sample_rate": 22050, "output_audio_codec": "mp3"}
                r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=voice._headers(), json=body, timeout=30)
                clips.append(r.json()["audios"][0] if r.status_code == 200 else None)
            rows.append((lang, name, name == mine, clips))
    parts = ["<!doctype html><meta charset=utf-8><title>HaanJi voice audition</title><style>body{font:15px system-ui;margin:24px}"
             "td{padding:6px 10px;border-bottom:1px solid #ddd}.cur{background:#fff6d6}</style><h1>HaanJi voice audition</h1>"
             "<p>The highlighted row is the voice in use. Same three lines for every voice. Tell the team which one sounds like a "
             "warm, clear woman, then edit <code>data/lang/voices.yaml</code>.</p><table>"]
    for lang, name, cur, clips in rows:
        audio = "".join(f'<audio controls preload=none src="data:audio/mp3;base64,{c}"></audio> ' if c else "(failed) " for c in clips)
        parts.append(f'<tr class="{"cur" if cur else ""}"><td>{html.escape(lang)}</td><td>{html.escape(name)}</td><td>{audio}</td></tr>')
    Path(out).write_text("".join(parts) + "</table>")
    print(f"wrote {out}: {len(rows)} voices, {sum(c is not None for r in rows for c in r[3])} clips")


if __name__ == "__main__":
    main(*sys.argv[1:2])
