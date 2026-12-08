"""HTTP API for the browser call screen and the agent desk.

Run: uv run uvicorn haanji.api:app --reload --app-dir backend
"""
from __future__ import annotations

import os
import threading
from dataclasses import asdict
from pathlib import Path

import time

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from haanji.dialogue.engine import CallEngine, Reply
from haanji.config import load_env
from haanji.runtime import Runtime
from haanji.lang.registry import NATIVE_UNDERSTANDING, from_sarvam, stt_plan
from haanji.voice.chunking import first_and_rest
from haanji.voice.sarvam import SarvamError, SarvamVoice

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
LEDGER_PATH = os.environ.get("HAANJI_LEDGER", str(Path(__file__).resolve().parents[2] / "haanji_ledger.sqlite"))

app = FastAPI(title="HaanJi", version="0.1.0",
              description="Multilingual inbound voice agent. Core banking is SIMULATED.")
rt = Runtime.create(LEDGER_PATH)
load_env()
calls: dict[str, CallEngine] = {}
voice = SarvamVoice()
call_langs: dict[str, str] = {}  # call_id -> caller language once the speech model has heard it
_lock = threading.Lock()


class StartCall(BaseModel):
    customer_index: int | None = Field(None, description="demo: which synthetic customer is calling")
    caller_mobile: str | None = None


class Say(BaseModel):
    text: str = Field(..., max_length=500)


class Keypad(BaseModel):
    digits: str = Field(..., pattern=r"^\d{4,8}$")


def _reply(e: CallEngine, r: Reply) -> dict:
    return {**asdict(r), "call_id": e.s.call_id, "tier": int(e.s.tier), "awaiting": e.awaiting,
            "ended": e.ended, "outcome": e.outcome, "source": "SIMULATED_CBS"}


def _call(call_id: str) -> CallEngine:
    e = calls.get(call_id)
    if not e:
        raise HTTPException(404, "unknown call")
    return e


@app.get("/api/health")
def health():
    return {"ok": True, "ledger_chain_ok": rt.ledger.verify()[0], "core_banking": "SIMULATED"}


@app.get("/api/demo/customers")
def demo_customers(limit: int = 12):
    """Demo picker only: who can 'call'. Shows masked data, plus the verification hint a real caller would know."""
    out = []
    for i, c in enumerate(list(rt.bank._customers.values())[:limit]):
        out.append({"index": i, "first_name": c["name"].split()[0], "mobile_masked": c["mobile"][:2] + "XXXXXX" + c["mobile"][-2:],
                    "accounts": len(c["savings_accounts"]), "has_fd": bool(c["fd"]), "has_loan": bool(c["loan"]),
                    "has_credit_card": bool(c["credit_card"]), "debit_card_last4_hint": c["debit_card"]["last4"]})
    return out


@app.post("/api/calls")
def start_call(body: StartCall):
    mobile = body.caller_mobile
    if body.customer_index is not None:
        mobile = list(rt.bank._customers.values())[body.customer_index % len(rt.bank._customers)]["mobile"]
    with _lock:
        e = rt.new_call(mobile)
        calls[e.s.call_id] = e
    return _reply(e, e.greet())


@app.post("/api/calls/{call_id}/say")
def say(call_id: str, body: Say):
    e = _call(call_id)
    with _lock:
        return _reply(e, e.handle(body.text))


@app.post("/api/calls/{call_id}/keypad")
def keypad(call_id: str, body: Keypad):
    e = _call(call_id)
    with _lock:
        return _reply(e, e.keypad(body.digits))


@app.get("/api/calls/{call_id}/sms")
def sms(call_id: str):
    """SIMULATED SMS inbox of the caller's phone (stands in for the bank's OTP delivery)."""
    _call(call_id)
    code = rt.sms_outbox.get(call_id)
    return {"messages": [f"AU Bank: {code} is your one-time code for this call. Never share it."] if code else []}


@app.post("/api/calls/{call_id}/hangup")
def hangup(call_id: str):
    e = _call(call_id)
    with _lock:
        e.hangup()
    return {"ended": True, "outcome": e.outcome}


@app.get("/api/voice/status")
def voice_status():
    return {"server_voice": voice.enabled, "stt_model": voice.stt_model, "tts_model": voice.tts_model,
            "speaker": voice.speaker, "fallback": "browser Web Speech API"}


@app.post("/api/calls/{call_id}/speak")
def speak_turn(call_id: str, audio: UploadFile = File(...)):
    """One voice turn: caller audio -> Sarvam STT -> engine -> Sarvam TTS. Timings go to the ledger."""
    e = _call(call_id)
    if not voice.enabled:
        raise HTTPException(503, "server voice not configured")
    data = audio.file.read()
    if len(data) > 2_000_000:
        raise HTTPException(413, "audio turn too long")
    name, ctype = audio.filename or "turn.wav", audio.content_type or "audio/wav"
    try:
        mode, code = stt_plan(call_langs.get(call_id))
        stt = voice.transcribe(data, name, ctype, mode=mode, language_code=code)
        heard_lang = call_langs.get(call_id) or from_sarvam(stt.language_code)
        if heard_lang and heard_lang not in ("en", "hi") and call_id not in call_langs:
            # first time we hear a regional language: remember it and re-hear this turn the right way
            call_langs[call_id] = heard_lang
            mode, code = stt_plan(heard_lang)
            stt2 = voice.transcribe(data, name, ctype, mode=mode, language_code=code)
            stt2.ms += stt.ms
            stt = stt2
    except SarvamError as err:
        raise HTTPException(502, str(err)) from err
    lang_hint = call_langs.get(call_id) if call_langs.get(call_id) not in NATIVE_UNDERSTANDING else None
    if not stt.transcript.strip():
        return {"heard": "", "empty": True}
    t0 = time.perf_counter()
    with _lock:
        r = e.handle(stt.transcript, lang_hint=lang_hint)
    engine_ms = (time.perf_counter() - t0) * 1000
    out = _reply(e, r)
    first, rest = first_and_rest(r.speak)
    try:
        # speak the first sentence as soon as it's ready; the browser fetches the rest meanwhile
        tts = voice.synthesize(first, r.lang)
        out.update(audio_b64=tts.audio_b64, audio_codec=tts.codec, speak_rest=rest)
        tts_ms = tts.ms
    except SarvamError:
        out.update(audio_b64=None)
        tts_ms = None
    out["heard"] = stt.transcript
    out["timings_ms"] = {"stt": round(stt.ms), "engine": round(engine_ms, 1), "tts": round(tts_ms) if tts_ms else None}
    rt.ledger.append("latency", {"call_id": call_id, **out["timings_ms"], "stt_lang": stt.language_code})
    return out


@app.get("/api/calls/{call_id}/filler")
def filler(call_id: str):
    """Short acknowledgement in the caller's current language, played if a lookup takes a moment."""
    from haanji.dialogue.templates import say
    e = _call(call_id)
    return {"text": say("filler", e.lang), "lang": e.lang}


class Metric(BaseModel):
    name: str = Field(pattern="^(barge_in_stop_ms|filler_played)$")
    value: float = Field(ge=0, le=60000)


@app.post("/api/calls/{call_id}/metrics")
def metric(call_id: str, m: Metric):
    """Client-side voice timings (e.g. how fast playback stopped when the caller interrupted)."""
    _call(call_id)
    rt.ledger.append("voice_metric", {"call_id": call_id, "name": m.name, "value": round(m.value, 1)})
    return {"ok": True}


@app.post("/api/tts")
def tts_only(body: Say, lang: str = "hinglish"):
    """Speak a reply with the server voice (used for the greeting and keypad turns)."""
    if not voice.enabled:
        raise HTTPException(503, "server voice not configured")
    try:
        t = voice.synthesize(body.text, lang)
    except SarvamError as err:
        raise HTTPException(502, str(err)) from err
    return {"audio_b64": t.audio_b64, "audio_codec": t.codec, "ms": round(t.ms)}


@app.get("/api/analytics")
def analytics():
    """Containment, transfers, unresolved needs, friction, languages, security and latency."""
    from haanji.ledger.analytics import compute
    out = compute(rt.ledger.events())
    out["ledger_chain_ok"] = rt.ledger.verify()[0]
    return out


@app.get("/dashboard")
def dashboard():
    return FileResponse(FRONTEND / "dashboard.html")


@app.get("/api/ledger/{call_id}")
def ledger(call_id: str):
    return {"events": rt.ledger.events(call_id), "chain_ok": rt.ledger.verify()[0]}


if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")
