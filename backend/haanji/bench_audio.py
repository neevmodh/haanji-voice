"""HaanJi-Bench, audio mode: does HaanJi still understand callers on a noisy phone line?

Each test line is spoken by a Sarvam stock voice (a different voice from HaanJi's own) as
8 kHz, 16-bit audio, the bandwidth of an ordinary phone call. White noise is then mixed in
at 20, 10 and 5 dB signal-to-noise ratio, and the audio goes through the same hearing code
as live calls (`voice.sarvam.hear`) and the same understanding rules (rules only, no
language model). A case passes if the caller's request is understood correctly: the right
intent, or the right knowledge card for a product question.

Limitations: synthetic voices are cleaner and more regular than real callers; white noise
is harsher than street or babble noise at the same level, but less varied. AU's sample
call recordings, when received, should be added as a real-speech set.
Needs SARVAM_API_KEY. Run: uv run haanji bench --audio
"""
from __future__ import annotations

import io
import math
import random
import statistics
import struct
import wave
from difflib import SequenceMatcher
from pathlib import Path

import httpx

from haanji.lang.roman import spoken_language
from haanji.dialogue.nlu import parse
from haanji.kb import KnowledgeBase
from haanji.lang.registry import sarvam_code
from haanji.voice.sarvam import BASE, SarvamVoice, hear

RATE = 8000
NOISE_DB = [None, 20, 10, 5]
# First run (8 Dec 2026), kept so later fixes can't hide it: hearing was perfect at every noise
# level, but one English line was understood wrongly at all four ("did not do it" was not
# recognised as NOT_ME, so a fraud report read as a balance request). Fixed in the concept stage.
FIRST_RUN = "56/60 understood (93%); 4 wrong intents, all the same English fraud line"

# (language, caller voice, what the caller says, expected: "intent:<name>" or "kb:<card id>")
CASES = [
    ("hinglish", "amit_hi_conversational", "Mera balance kitna hai abhi?", "intent:balance"),
    ("hinglish", "kabir_hi_conversational", "Mera debit card kho gaya hai, jaldi block karo.", "intent:block_card"),
    ("hinglish", "rahul_hi_conversational", "Senior citizen ke liye ek saal ki FD ka rate kya hai?", "kb:fd_rate_senior_1y"),
    ("en", "dev_en_conversational", "Someone took money from my account and I did not do it.", "intent:fraud_report"),
    ("en", "neha_en_customer", "What documents do I need to open a savings account?", "kb:account_opening_documents"),
    ("en", "rohan_en_recovery", "Please turn off online transactions on my card.", "intent:card_channel"),
    ("hi", "aditya_hi_conversational", "मेरा क्रेडिट कार्ड का बिल कितना है?", "intent:credit_card_info"),
    ("hi", "mohit_hi_conversational", "मुझे किसी इंसान से बात करनी है।", "intent:human"),
    ("gu", "bhavik_gu_conversation", "મારા ખાતામાં બેલેન્સ કેટલું છે?", "intent:balance"),
    ("gu", "pooja_gu_conversational", "સિનિયર સિટીઝન માટે એફડી દર શું છે?", "kb:fd_rate_senior_1y"),
    ("mr", "nilesh_mr_conversation", "माझे डेबिट कार्ड हरवले आहे, ब्लॉक करा.", "intent:block_card"),
    ("mr", "nilesh_mr_conversation", "माझा कर्जाचा हप्ता किती आहे?", "intent:loan_info"),
    ("ta", "aravind_ta_ads", "என் டெபிட் கார்டு தொலைந்துவிட்டது, அதை பிளாக் செய்யுங்கள்.", "intent:block_card"),
    ("te", "pooja_te_conversation", "నా ఖాతాలో బ్యాలెన్స్ ఎంత ఉంది?", "intent:balance"),
    ("bn", "arnab_bn_conversation", "সিনিয়র সিটিজেনদের জন্য এক বছরের FD সুদের হার কত?", "kb:fd_rate_senior_1y"),
]
TTS_LANG = {"hinglish": "hi"}


def _speak(v: SarvamVoice, text: str, lang: str, speaker: str) -> list[int]:
    r = httpx.post(f"{BASE}/text-to-speech", headers={"api-subscription-key": v.key}, timeout=30, json={
        "text": text, "language_code": sarvam_code(TTS_LANG.get(lang, lang)), "model": v.tts_model,
        "speaker": speaker, "speech_sample_rate": RATE, "output_audio_codec": "linear16"})
    r.raise_for_status()
    import base64
    pcm = base64.b64decode(r.json()["audios"][0])
    return list(struct.unpack(f"<{len(pcm) // 2}h", pcm[: len(pcm) // 2 * 2]))


def add_noise(samples: list[int], snr_db: float | None, seed: int) -> list[int]:
    if snr_db is None:
        return samples
    rng = random.Random(seed)
    power = statistics.fmean(s * s for s in samples) or 1.0
    sigma = math.sqrt(power / (10 ** (snr_db / 10)))
    return [max(-32768, min(32767, int(s + rng.gauss(0, sigma)))) for s in samples]


def to_wav(samples: list[int]) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def _understood(heard: str, expect: str, kb: KnowledgeBase) -> tuple[bool, str]:
    kind, want = expect.split(":", 1)
    if kind == "intent":
        got = parse(heard).intent
        return got == want, got
    p = parse(heard)
    if p.intent not in ("unknown", "kb_question"):     # a product question: the knowledge base answers it
        return False, p.intent
    hits = kb.search(heard)
    got = hits[0].card["id"] if hits else "none"
    return got == want, got


def run(write: bool = True) -> dict:
    v = SarvamVoice()
    if not v.enabled:
        raise SystemExit("Set SARVAM_API_KEY in .env first.")
    from haanji.bench import bench_kb
    kb = bench_kb()
    rows = []
    for i, (lang, speaker, text, expect) in enumerate(CASES):
        clean = _speak(v, text, lang, speaker)
        for snr in NOISE_DB:
            audio = to_wav(add_noise(clean, snr, seed=i))
            stt, _hint = hear(v, audio, "turn.wav", "audio/wav")
            ok, got = _understood(stt.transcript, expect, kb)
            same_script = lang in ("en", "hinglish", "gu", "mr")
            sim = SequenceMatcher(None, text.lower(), stt.transcript.lower()).ratio() if same_script else None
            rows.append({"lang": lang, "snr_db": snr, "text": text, "heard": stt.transcript, "expected": expect,
                         "got": got, "ok": ok, "lang_heard": spoken_language(stt.transcript, "hinglish"), "stt_ms": round(stt.ms),
                         "similarity": round(sim, 2) if sim is not None else None})
    out = {"rows": rows, "summary": _summary(rows)}
    if write:
        Path(__file__).resolve().parents[2].joinpath("bench", "audio_report.md").write_text(_report(out))
    return out


def _summary(rows: list[dict]) -> dict:
    by_snr = {}
    for snr in NOISE_DB:
        rs = [r for r in rows if r["snr_db"] == snr]
        by_snr["clean" if snr is None else f"{snr} dB"] = {
            "understood": sum(r["ok"] for r in rs), "n": len(rs),
            "stt_ms_p50": statistics.median(r["stt_ms"] for r in rs)}
    by_lang = {}
    for r in rows:
        b = by_lang.setdefault(r["lang"], [0, 0])
        b[0] += r["ok"]
        b[1] += 1
    return {"by_noise": by_snr, "by_language": by_lang}


def _report(out: dict) -> str:
    s, rows = out["summary"], out["rows"]
    lines = [
        "# HaanJi-Bench: audio mode (phone-line audio with noise)", "",
        "Each line is spoken by a Sarvam stock voice as **8 kHz phone-band audio**, with white noise mixed in at",
        "20, 10 and 5 dB SNR, then heard by the same code as live calls and understood by the rules alone",
        "(no language model). Pass = the right intent, or the right knowledge card for a product question.", "",
        f"First run, before a fix it prompted: {FIRST_RUN}.", "",
        "| Audio | Understood | Speech-to-text p50 |", "|---|---|---|",
    ]
    for k, v in s["by_noise"].items():
        lines.append(f"| {k} | {v['understood']}/{v['n']} ({100 * v['understood'] / v['n']:.0f}%) | {v['stt_ms_p50']:.0f} ms |")
    lines += ["", "| Language | Understood (all noise levels) |", "|---|---|"]
    lines += [f"| {k} | {v[0]}/{v[1]} |" for k, v in s["by_language"].items()]
    misses = [r for r in rows if not r["ok"]]
    lines += ["", "## Misses", ""]
    if not misses:
        lines.append("None.")
    for r in misses:
        snr = "clean" if r["snr_db"] is None else f"{r['snr_db']} dB"
        lines.append(f"- [{r['lang']}, {snr}] said \"{r['text']}\" → heard \"{r['heard']}\" → `{r['got']}` "
                     f"(expected `{r['expected']}`)")
    lines += ["", "## Limitations", "",
              "- Synthetic voices are clearer and more regular than real callers; this is an upper bound for accent",
              "  robustness, not a measurement of it. AU's sample recordings should be added when received.",
              "- White noise is one kind of noise; street, babble and handset noise behave differently.",
              "- Tamil, Telugu and Bengali are heard via translation to English; Marathi and Gujarati in their own script.",
              "- 15 lines × 4 noise levels is a small sample; treat differences of one or two cases as noise.", ""]
    return "\n".join(lines)
