"""HTTP API for the browser call screen and the agent desk.

Run: uv run uvicorn haanji.api:app --reload --app-dir backend
"""
from __future__ import annotations

import base64
import contextlib
import hmac
import json
import logging
import os
import re
import threading
from dataclasses import asdict
from pathlib import Path

import time

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from haanji import call_record, whatsapp
from haanji.dialogue import summary as call_summary
from haanji.dialogue.engine import CallEngine, Reply
from haanji.config import load_env
from haanji.lang.scripts import add_scripts, heard_scripts, two_scripts
from haanji.gate.lockout import Lockouts
from haanji.ledger import cost
from haanji.ledger.calls import owner_code, written_later
from haanji.ledger.store import tables_ready
from haanji.recordings import CallTape, Recordings
from haanji.runtime import Runtime, phone_details
from haanji.shared import Shared, SharedLockouts
from haanji.state import StateError, dump as dump_state, load as load_state
from haanji.voice.chunking import first_and_rest
from haanji.voice.echo import is_self_echo
from haanji.voice.elevenlabs import VoiceChain, build_voice
from haanji.voice.sarvam import SarvamError, SarvamVoice, hear, pace_for
from haanji.voice.tts_stream import for_call

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
log = logging.getLogger("haanji")
_DEFAULT_LEDGER = "/tmp/haanji_ledger.sqlite" if os.environ.get("VERCEL") else str(Path(__file__).resolve().parents[2] / "haanji_ledger.sqlite")
LEDGER_PATH = os.environ.get("HAANJI_LEDGER", _DEFAULT_LEDGER)
# A shared PostgreSQL ledger, so every serverless instance writes to one chain and the dashboard and desk see every
# call. Vercel's Neon integration sets DATABASE_URL; HAANJI_DATABASE_URL wins when both are set.
DATABASE_URL = next((os.environ[k] for k in ("HAANJI_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL")
                     if os.environ.get(k, "").startswith(("postgres://", "postgresql://"))), None)

app = FastAPI(title="HaanJi", version="0.1.0",
              description="Multilingual inbound voice agent. Core banking is SIMULATED.")


shared = Shared()                     # several servers together; off unless HAANJI_SHARED_URL is set


def _lockouts() -> Lockouts:
    return SharedLockouts(shared) if shared.on else Lockouts()


def _runtime(database_url: str | None = DATABASE_URL, ledger_path: str = LEDGER_PATH) -> Runtime:
    if database_url:
        if tables_ready():           # several servers, one record: a server that cannot reach it must not take calls
            return Runtime.create(database_url, lockouts=_lockouts())
        try:
            return Runtime.create(database_url, lockouts=_lockouts())
        except Exception as err:     # an unreachable database must never take the call line down
            # the error text names the failing statement, never the connection string
            log.warning("shared ledger unavailable, using the local file: %s: %s", type(err).__name__,
                        str(err).splitlines()[0][:200] if str(err) else "")
    return Runtime.create(ledger_path, lockouts=_lockouts())


rt = _runtime()
recordings = Recordings()             # the voice of each call; off unless HAANJI_RECORDINGS names a folder


@app.middleware("http")
async def _one_ledger_write_per_request(request: Request, call_next):
    """With the shared database, a request's ledger events go out in one write when it ends, not one per event."""
    from starlette.concurrency import run_in_threadpool
    rt.ledger.begin_batch()
    try:
        return await call_next(request)
    finally:
        try:
            await run_in_threadpool(rt.ledger.end_batch)
        except Exception as err:          # held rows stay queued for the next write; the caller's reply is unaffected
            log.warning("ledger write deferred: %s", type(err).__name__)


@app.middleware("http")
async def _browser_safety_headers(request: Request, call_next):
    """The same on every host: no guessing of file types, no page of ours inside another site's frame, microphone for us only."""
    r = await call_next(request)
    for k, v in SAFETY_HEADERS.items():
        r.headers.setdefault(k, v)
    if request.url.path.endswith((".js", ".css")) or r.headers.get("content-type", "").startswith("text/html"):
        # a browser asks before it uses its saved copy, of the page too: nobody runs last week's page
        r.headers.setdefault("cache-control", "no-cache")
    if SERVER_NAME:
        r.headers["x-haanji-server"] = SERVER_NAME
    if request.headers.get("x-forwarded-proto") == "https":
        r.headers.setdefault("strict-transport-security", "max-age=63072000; includeSubDomains")
    return r


SERVER_NAME = os.environ.get("HAANJI_SERVER_NAME", "")      # shown in a header, to see which of several servers answered
SAFETY_HEADERS = {"x-content-type-options": "nosniff", "referrer-policy": "strict-origin-when-cross-origin",
                  "x-frame-options": "SAMEORIGIN", "permissions-policy": "microphone=(self), camera=(), geolocation=()"}
load_env()
calls: dict[str, CallEngine] = {}
voice = SarvamVoice()   # streaming and phone calls (Sarvam websockets)
turn_voice = build_voice()   # turn-by-turn web voice: Sarvam first, ElevenLabs if it fails (HAANJI_VOICE=elevenlabs flips it)
_lock = threading.Lock()
call_seen: dict[str, float] = {}                # call_id -> last time anything touched it
call_locks: dict[str, threading.Lock] = {}      # one lock per call: a long turn on one call never blocks another
ENDED_KEEP_S, IDLE_KEEP_S = 300.0, 1800.0


def _setting(name: str, default: int) -> int:
    """A demo limit. A final where many judges share one office address needs higher ones than a public page."""
    value = os.environ.get(name, "")
    return int(value) if value.isdigit() and int(value) > 0 else default


WS_MAX_PER_IP, WS_PER_MINUTE = _setting("HAANJI_WS_PER_IP", 4), _setting("HAANJI_WS_PER_MINUTE", 10)
VOICE_PER_MINUTE = _setting("HAANJI_VOICE_PER_MINUTE", 40)
CALLS_PER_MINUTE, MAX_CALLS = _setting("HAANJI_CALLS_PER_MINUTE", 30), _setting("HAANJI_MAX_CALLS", 500)
DEMO_CUSTOMERS = 12             # the picker's few; the rest of the demo records are never listed
_ws_open: dict[str, int] = {}
_ws_hits: dict[str, list[float]] = {}


_turn_model_cache: list = []


def _turn_model():
    """The optional Smart Turn model (HAANJI_SMART_TURN=1), loaded once. A model that cannot load means no model, never a failed call."""
    if not _turn_model_cache:
        try:
            from haanji.voice.turns import load_smart_turn
            _turn_model_cache.append(load_smart_turn())
        except Exception as err:  # noqa: BLE001 - missing package, bad checksum, no network
            print(f"[smart-turn] not loaded: {err}")
            _turn_model_cache.append(None)
    return _turn_model_cache[0]


def call_lock(call_id: str):
    with _lock:
        local = call_locks.setdefault(call_id, threading.Lock())
    return _SharedTurn(call_id, local) if shared.on else local


class _SharedTurn:
    """With several servers: this turn is the only one anywhere, and the call as it stands afterwards is there for the next one.
    A streaming call keeps one of these and uses it for every turn."""

    def __init__(self, call_id: str, local: threading.Lock):
        self.call_id, self.local, self.everywhere = call_id, local, None

    def __enter__(self):
        self.local.acquire()
        try:
            self.everywhere = shared.turn(self.call_id)
            self.everywhere.__enter__()
        except BaseException:
            self.local.release()
            raise

    def __exit__(self, *err):
        try:
            e = calls.get(self.call_id)
            if e is not None:
                e.shared_version = getattr(e, "shared_version", 0) + 1
                shared.save_call(self.call_id, e.shared_version, dump_state(rt, e))
        finally:
            try:
                self.everywhere.__exit__(None, None, None)
            finally:
                self.local.release()


def _newest(call_id: str, e: CallEngine | None) -> CallEngine | None:
    """The call as the last server to take a turn left it."""
    found = shared.load_call(call_id) if shared.on else None
    if found and found[0] > getattr(e, "shared_version", 0):
        try:
            e, _ = load_state(rt, found[1], call_id)
        except StateError as err:
            log.warning("shared call not usable: %s", err)
            return e
        with _lock:
            calls[call_id] = e
    return e


def _taken_over(call_id: str, e: CallEngine) -> bool:
    """Another server has gone on with this call: here it is only an old copy, to be dropped without a goodbye."""
    found = shared.load_call(call_id) if shared.on else None
    return bool(found and found[0] > getattr(e, "shared_version", 0))


@contextlib.contextmanager
def _turn(call_id: str, state: str | None):
    e = _call(call_id, state)
    with call_lock(call_id):
        yield _newest(call_id, e) or e


def evict_calls(now: float | None = None) -> list[str]:
    """Drop calls that ended more than 5 minutes ago or sat idle for 30; each is hung up first so the ledger closes it."""
    now = time.time() if now is None else now
    dropped = []
    with _lock:
        for cid, e in list(calls.items()):
            seen = call_seen.setdefault(cid, now)
            if (e.ended and now - seen > ENDED_KEEP_S) or now - seen > IDLE_KEEP_S:
                if not _taken_over(cid, e):
                    e.hangup()
                for table in (calls, call_seen, call_locks):
                    table.pop(cid, None)
                dropped.append(cid)
    return dropped


def ws_admit(ip: str, now: float | None = None) -> bool:
    """Per-IP limit on stream sockets: at most 4 open at once and 10 new ones a minute."""
    now = time.time() if now is None else now
    with _lock:
        recent = [t for t in _ws_hits.get(ip, []) if now - t < 60]
        if _ws_open.get(ip, 0) >= WS_MAX_PER_IP or len(recent) >= WS_PER_MINUTE:
            return False
        _ws_hits[ip] = recent + [now]
        _ws_open[ip] = _ws_open.get(ip, 0) + 1
    return True


def ws_release(ip: str) -> None:
    with _lock:
        _ws_open[ip] = max(0, _ws_open.get(ip, 1) - 1)


def _ws_ip(ws) -> str:
    return (ws.headers.get("x-forwarded-for") or (ws.client.host if ws.client else "?")).split(",")[0].strip()


@app.on_event("startup")
async def _start_eviction():
    import asyncio

    await asyncio.to_thread(_knowledge)              # approved cards are in use before the first call

    async def loop():
        minute = 0
        while True:
            if minute % 60 == 0:
                await asyncio.to_thread(recordings.prune)      # recordings past their time are deleted, checked every hour
            minute += 1
            await asyncio.sleep(60)
            evict_calls()
    asyncio.create_task(loop())


class StartCall(BaseModel):
    customer_index: int | None = Field(None, description="demo: which synthetic customer is calling")
    caller_mobile: str | None = None
    visitor: str | None = Field(None, min_length=8, max_length=64, description="random id of one open page: its calls share one copy of the demo records")
    lang: str | None = Field(None, description="language the caller picked (hinglish, en, hi, mr, gu, ta, ...)")
    me: str | None = Field(None, max_length=64, description="random key this browser keeps, so that it can find its own calls again; only a one-way code of it is stored")


class Say(BaseModel):
    text: str = Field(..., max_length=500)


class Keypad(BaseModel):
    digits: str = Field(..., pattern=r"^\d{1,8}$")


def _now(e: CallEngine) -> dict:
    """What the call page shows beside the words, the same for typed, turn-by-turn and streamed replies."""
    cid = e.s.call_id
    return {"call_id": cid, "tier": int(e.s.tier), "awaiting": e.awaiting,
            # the turn in plain words: what HaanJi took the sentence to be about, and what the gate decided before the reply
            **call_record.turn(getattr(e, "turn_intent", None), e._turn_gate, e.guard_hit.kind if e.guard_hit else None),
            "action": call_record.action_card(e.s.pending if e.awaiting == "confirm" else None, e._turn_gate),
            "missing": (e.clarify or {}).get("field") if e.awaiting == "clarify" else None,      # the detail HaanJi has just asked for
            "texted": e.texted, "can_text": e.can_text,          # details by SMS: the message sent in this turn; whether the last answer can be sent
            "specialist": e.specialist_name, "specialist_id": e.specialist, "slow": e.slow, "calm": e.calm, "ended": e.ended, "outcome": e.outcome, "source": "SIMULATED_CBS",
            # encrypted snapshot of the call, so any server instance can take the next turn
            "state": dump_state(rt, e)}


def _reply(e: CallEngine, r: Reply) -> dict:
    return {**asdict(r), **_now(e), "both": two_scripts(r.text, r.lang)}


MAX_TURNS = _setting("HAANJI_MAX_TURNS", 60)
AWAY_WEB_S, AWAY_PHONE_S = 15.0, 20.0     # quiet this long: "are you there?" (see watch_caller)


def _call(call_id: str, state: str | None = None) -> CallEngine:
    e = _newest(call_id, calls.get(call_id))
    if state:
        # On serverless hosting this instance may hold an older copy of the call than the snapshot
        # the browser sends back. The snapshot wins when it has more turns; an equal or newer copy in
        # memory (for example a streaming call running on this instance) is kept.
        try:
            sent, _ = load_state(rt, state, call_id)
        except StateError as err:
            raise HTTPException(409, str(err)) from err
        if e is None or len(sent.history) > len(e.history):
            e = sent
            with _lock:
                calls[call_id] = e
    if not e:
        raise HTTPException(404, "unknown call")
    call_seen[call_id] = time.time()
    if len(e.history) > MAX_TURNS:
        raise HTTPException(429, "this demo call is too long; please start a new one")
    return e


_hits: dict[str, list[float]] = {}


def _ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()


def _limit(request: Request, per_minute: int | None = None, what: str = "voice requests") -> None:
    """Small per-client limit: on the endpoints that spend speech credits, on new calls and on staff sign-in."""
    key, now = _ip(request) if what == "voice requests" else f"{what}|{_ip(request)}", time.time()
    everywhere = shared.hit(key, per_minute or VOICE_PER_MINUTE) if shared.on else None
    with _lock:
        recent = [t for t in _hits.get(key, []) if now - t < 60]
        if not everywhere if everywhere is not None else len(recent) >= (per_minute or VOICE_PER_MINUTE):      # all servers' count, else our own
            raise HTTPException(429, f"too many {what}; wait a minute")
        recent.append(now)
        _hits[key] = recent
        if len(_hits) > 10_000:                    # forget addresses that have been quiet
            for k in [k for k, v in _hits.items() if now - v[-1] >= 60]:
                _hits.pop(k)


_chain: dict = {"at": 0.0, "ok": False}


def _chain_ok(max_age_s: float = 30.0) -> bool:
    """The audit chain, re-checked at most twice a minute: the health check is public and reads every record."""
    now = time.time()
    if now - _chain["at"] > max_age_s:
        try:
            _chain["ok"] = rt.ledger.verify()[0]
        except Exception:
            _chain["ok"] = False
        _chain["at"] = now
    return _chain["ok"]


@app.get("/api/ready")
def ready():
    """For a load balancer, every second or two: this server answers. The full check of the record is /api/health."""
    return {"ok": True, "server": SERVER_NAME}


@app.get("/api/health")
def health():
    more = {"shared": shared.status, "server": SERVER_NAME} if shared.on else {}
    return {"ok": True, **more, "ledger_chain_ok": _chain_ok(), "ledger_encrypted": rt.ledger.encrypted,
            "ledger_store": rt.ledger.backend, "core_banking": "SIMULATED"}


@app.get("/api/demo/customers")
def demo_customers(limit: int = DEMO_CUSTOMERS):
    """Demo picker only: who can 'call'. Shows masked data, plus the verification hint a real caller would know."""
    out = []
    for i, c in enumerate(list(rt.bank._customers.values())[:max(1, min(limit, DEMO_CUSTOMERS))]):
        out.append({"index": i, "first_name": c["name"].split()[0], "mobile_masked": c["mobile"][:2] + "XXXXXX" + c["mobile"][-2:],
                    "accounts": len(c["savings_accounts"]), "has_fd": bool(c["fd"]), "has_loan": bool(c["loan"]),
                    "has_credit_card": bool(c["credit_card"]), "debit_card_last4_hint": (c["debit_card"] or {}).get("last4")
                    or c["savings_accounts"][0]["account_number"][-4:],
                    # last four digits of each product, so a tester can say "account ending 1234"
                    "refs": [f"{a['account_type'].title()} account ··{a['account_number'][-4:]}" for a in c["savings_accounts"]]
                    + ([f"Debit card ··{c['debit_card']['last4']}"] if c["debit_card"] else [])
                    + ([f"Credit card ··{c['credit_card']['last4']}"] if c["credit_card"] else [])})
    return out


@app.post("/api/calls")
def start_call(body: StartCall, request: Request):
    _limit(request, CALLS_PER_MINUTE, "new calls")
    if len(calls) >= MAX_CALLS:
        evict_calls()
        if len(calls) >= MAX_CALLS:
            raise HTTPException(503, "all lines are busy; please try again in a minute")
    mobile = body.caller_mobile
    if body.customer_index is not None:
        mobile = list(rt.bank._customers.values())[body.customer_index % len(rt.bank._customers)]["mobile"]
    with _lock:
        e = rt.new_call(mobile, bank=rt.bank_for(body.visitor),
                        callers=((f"visitor:{body.visitor}",) if body.visitor else ()) + (f"ip:{_ip(request)}",))
        calls[e.s.call_id] = e
    with call_lock(e.s.call_id):
        out = _reply(e, e.greet(body.lang))
    rt.book.open(e.s.call_id, owner_code(body.me), "web")
    return out


@app.post("/api/calls/{call_id}/say")
def say(call_id: str, body: Say, x_haanji_state: str | None = Header(None)):
    with _turn(call_id, x_haanji_state) as e:
        return {**_reply(e, e.handle(body.text)), "heard_both": heard_scripts(body.text, e.caller_lang)}


@app.post("/api/calls/{call_id}/keypad")
def keypad(call_id: str, body: Keypad, x_haanji_state: str | None = Header(None)):
    with _turn(call_id, x_haanji_state) as e:
        return _reply(e, e.keypad(body.digits))


@app.get("/api/calls/{call_id}/sms")
def sms(call_id: str, x_haanji_state: str | None = Header(None)):
    """SIMULATED SMS inbox of the caller's phone (stands in for the bank's OTP delivery)."""
    _call(call_id, x_haanji_state)
    code = rt.sms_outbox.get(call_id)
    return {"messages": [f"SIMULATED SMS: {code} is your one-time code for this call. Never share it."] if code else []}


class Line(BaseModel):
    text: str = Field(max_length=1000)


@app.post("/api/calls/{call_id}/english")
def english(call_id: str, body: Line, x_haanji_state: str | None = Header(None)):
    """An English subtitle for a line of this call, for the screen only: it is never spoken or saved. Only words said on this
    call are translated, and a translation that changes a number is dropped."""
    from haanji.lang import translate
    e = _call(call_id, x_haanji_state)
    lang = getattr(e, "lang", "en")
    if not any(t == body.text for _, t in e.history):
        raise HTTPException(404, "not a line of this call")
    both = two_scripts(body.text, lang)
    return {"english": None if lang == "en" else translate.shared().translate(both["native"] if both else body.text, lang, "en")}


@app.post("/api/calls/{call_id}/hangup")
def hangup(call_id: str, x_haanji_state: str | None = Header(None)):
    with _turn(call_id, x_haanji_state) as e:
        e.hangup()
    return {"ended": True, "outcome": e.outcome}


@app.get("/api/voice/status")
def voice_status():
    # live streaming runs on Sarvam's websockets, so it is offered only when Sarvam is the main voice
    streaming = voice.enabled and not os.environ.get("VERCEL") and isinstance(turn_voice.primary, SarvamVoice)
    from haanji.voice.elevenlabs import ElevenLabsVoice, speaks_first
    live = "ElevenLabs" if ElevenLabsVoice().enabled and speaks_first() else "Sarvam"      # who speaks on a live call (see _with_spare)
    return {"server_voice": turn_voice.enabled, "live_voice": live, "provider": turn_voice.primary.__class__.__name__.replace("Voice", ""),
            "streaming": streaming, "live_choices": ["elevenlabs", "sarvam"] if ElevenLabsVoice().enabled else ["sarvam"],
            "turn_voice": _turn_first("").get("first") or getattr(turn_voice.speaking, "name", ""), "stt_model": turn_voice.stt_model, "tts_model": turn_voice.speaking.tts_model,
            "speaker": turn_voice.speaking.speaker, "fallback": "browser Web Speech API"}


_live_voice: dict[str, str] = {}        # call_id -> the voice its live stream speaks with


def _turn_first(call_id: str) -> dict:
    """Who speaks in one-turn mode: Sarvam, as the page's list says. A call whose live line dropped keeps the voice it had."""
    if not isinstance(turn_voice, VoiceChain) or not isinstance(turn_voice.primary, SarvamVoice):
        return {}
    return {"first": _live_voice.get(call_id, "sarvam")}


def _spoken_by(call_id: str, made, text: str) -> None:
    """Whose voice said this: the cost of the call is counted at that company's price."""
    if who := getattr(made, "voice", ""):
        rt.ledger.append("voice_metric", {"call_id": call_id, "name": "spoken_by", "voice": who, "value": len(text)})


@app.post("/api/calls/{call_id}/speak")
def speak_turn(request: Request, call_id: str, audio: UploadFile = File(...), overlap: bool = Form(False),
               x_haanji_state: str | None = Header(None)):
    """One voice turn: caller audio -> Sarvam STT -> engine -> Sarvam TTS. Timings go to the ledger."""
    e = _call(call_id, x_haanji_state)
    if not turn_voice.enabled:
        raise HTTPException(503, "server voice not configured")
    _limit(request)
    data = audio.file.read()
    if len(data) > 2_000_000:
        raise HTTPException(413, "audio turn too long")
    name, ctype = audio.filename or "turn.wav", audio.content_type or "audio/wav"
    try:
        stt, lang_hint = hear(turn_voice, data, name, ctype)
    except SarvamError as err:
        raise HTTPException(502, str(err)) from err
    if not stt.transcript.strip():
        return {"heard": "", "empty": True}
    shown = next((t for role, t in reversed(e.history) if role == "agent"), None)
    # only speech that began while HaanJi was talking can be its echo; a caller repeating
    # the options HaanJi offered ("pehla khata, 0001") after it stopped is a real answer
    if overlap and (is_self_echo(stt.transcript, shown) or is_self_echo(stt.transcript, getattr(e, "last_spoken", None))):
        rt.ledger.append("voice_metric", {"call_id": call_id, "name": "self_echo_dropped", "value": 1})
        return {"heard": "", "empty": True, "echo": True}
    t0 = time.perf_counter()
    tape = CallTape(recordings, e)
    with call_lock(call_id):
        if (newest := _newest(call_id, e)) is not e:
            e, tape = newest, CallTape(recordings, newest)
        before, awaiting = tape.turns("caller"), e.awaiting
        r = e.handle(stt.transcript, lang_hint=lang_hint)
        if data[:4] == b"RIFF":
            tape.heard(stt.transcript, data, "wav", before, awaiting)
    engine_ms = (time.perf_counter() - t0) * 1000
    out = _reply(e, r)
    first, rest = first_and_rest(r.speak)
    try:
        # speak the first sentence as soon as it's ready; the browser fetches the rest meanwhile
        tts = turn_voice.synthesize(first, r.lang, **_turn_first(call_id), **({"pace": p} if (p := pace_for(r.lang, e.slow, e.calm)) else {}))
        out.update(audio_b64=tts.audio_b64, audio_codec=tts.codec, speak_rest=rest)
        tape.said(base64.b64decode(tts.audio_b64 or ""), tts.codec)
        tts_ms = tts.ms
        _spoken_by(call_id, tts, first)
    except SarvamError:
        out.update(audio_b64=None)
        tts_ms = None
    out["heard"], out["heard_both"] = stt.transcript, heard_scripts(stt.transcript, e.caller_lang)
    out["timings_ms"] = {"stt": round(stt.ms), "engine": round(engine_ms, 1), "tts": round(tts_ms) if tts_ms else None}
    rt.ledger.append("latency", {"call_id": call_id, **out["timings_ms"], "stt_lang": stt.language_code})
    return out


@app.websocket("/api/calls/{call_id}/stream")
async def stream_call(ws: WebSocket, call_id: str):
    """Streaming voice. Client sends 16 kHz mono PCM frames (binary) and small JSON controls
    ({"type":"keypad","digits":"123456"} or {"type":"hangup"}); the server sends JSON events
    (heard, reply, audio, stop, ended). Needs a long-lived server, not a serverless function."""
    import asyncio

    from haanji.voice.ears import Ear
    from haanji.voice.stream import VAD_WEB, StreamSession, SttSupervisor, watch_caller
    await ws.accept()
    ip = _ws_ip(ws)
    if not ws_admit(ip):
        await ws.close(code=4429)
        return
    try:
        await _stream(ws, call_id)
    finally:
        ws_release(ip)


STREAM_GRACE_S = 45.0           # a dropped stream leaves the call open this long, so the page can go on without it
_grace: set = set()


def _hang_up_if_nobody_returns(call_id: str) -> None:
    import asyncio
    left_at = call_seen[call_id] = time.time()

    async def later():
        await asyncio.sleep(STREAM_GRACE_S)
        e = calls.get(call_id)
        if e and _taken_over(call_id, e):
            with _lock:
                calls.pop(call_id, None)
        elif e and not e.ended and call_seen.get(call_id) == left_at:
            with call_lock(call_id):
                e.hangup()
    task = asyncio.create_task(later())
    _grace.add(task)
    task.add_done_callback(_grace.discard)


_fixed: list = []


def _with_spare(speech, call_id: str, want: str | None = None):
    """Two voices, so a streaming call never goes silent: one says what the other cannot. Sarvam speaks first and
    ElevenLabs is the spare; HAANJI_SPEAKER=elevenlabs swaps them, and the voice picked on the call page (`want`) goes before both."""
    from haanji.voice.elevenlabs import ElevenLabsVoice, SpareVoice, speaks_first
    from haanji.voice.tts_cache import CachedVoice, fixed_sentences
    if not _fixed:
        _fixed.append(fixed_sentences(rt.kb))
    spare = ElevenLabsVoice()
    if spare.enabled and (want == "elevenlabs" or want != "sarvam" and speaks_first()):
        speech, spare = spare, speech
    speech = CachedVoice(speech, _fixed[0])        # inside the spare voice: only the main voice is ever kept
    if not spare.enabled:
        return speech
    return SpareVoice(speech, spare, lambda: rt.ledger.append(
        "voice_metric", {"call_id": call_id, "name": "tts_spare_used", "value": 1}))


async def _stream(ws: WebSocket, call_id: str):
    import asyncio

    from haanji.voice.near import NearVoice
    from haanji.voice.ears import Ear
    from haanji.voice.stream import VAD_WEB, StreamSession, SttSupervisor, watch_caller
    e = _newest(call_id, calls.get(call_id))
    if not e or not voice.enabled:
        await ws.close(code=4404 if not e else 4503)
        return
    # the first message must be {"type":"auth","state": <the encrypted call state from the reply>} for THIS call
    try:
        first = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=5))
        if first.get("type") != "auth":
            raise StateError("no auth")
        load_state(rt, first.get("state", ""), call_id)
    except (StateError, ValueError, asyncio.TimeoutError, WebSocketDisconnect, KeyError, RuntimeError):
        with contextlib.suppress(Exception):
            await ws.close(code=4401)
        return
    call_seen[call_id] = time.time()
    holder: dict = {}
    speech = _with_spare(for_call(voice), call_id, first.get("voice"))                    # the text-to-speech socket when HAANJI_TTS=ws, else the plain requests
    _live_voice[call_id] = getattr(speech, "name", "") or "sarvam"
    while len(_live_voice) > 2000:
        _live_voice.pop(next(iter(_live_voice)))

    async def send(event: dict) -> None:
        if event.get("type") == "reply":         # the page needs the newest state and the active specialist here too
            event = {**event, **await asyncio.to_thread(_now, e), "both": two_scripts(event.get("text", ""), event.get("lang", "en"))}
        elif event.get("type") == "heard":
            event = {**event, "both": heard_scripts(event.get("text") or "", e.caller_lang)}
        await ws.send_json(event)
    session = StreamSession(e, speech, send, rt.ledger, lock=call_lock(call_id), turn_model=_turn_model(),
                            tape=CallTape(recordings, e))
    session.show_timing = True
    if first.get("pcm") is True:                # a page that can play a sentence while it is still being made
        session.piece_codec = "pcm24"
    # reopened if Sarvam closes it; the caller's language so far is used each time
    ear = SttSupervisor(lambda: Ear(voice.key, VAD_WEB), session)
    holder["ear"] = ear
    near = NearVoice() if os.environ.get("HAANJI_NEAR_VOICE", "1") != "0" else bytes
    goodbye = False                             # True once the caller hung up; a dropped line is not a goodbye

    async def go_on_turn_by_turn():
        await ws.send_json({"type": "switch", "reason": "speech recognition unavailable"})
    session.on_stt_down = go_on_turn_by_turn
    try:
        await session.greet()
        listener = asyncio.create_task(ear.run())
        watcher = asyncio.create_task(watch_caller(session, AWAY_WEB_S))
        try:
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    pcm = near(msg["bytes"])            # a television or another person in the room becomes silence
                    if pcm:
                        session.feed(pcm)
                        await ear.send_audio(pcm)
                elif msg.get("text"):
                    ctl = json.loads(msg["text"])
                    if ctl.get("type") == "keypad" and str(ctl.get("digits", "")).isdigit():
                        if session.speaking:
                            await session.barge_in()
                        session.on_keypad(str(ctl["digits"]))
                    elif ctl.get("type") == "say" and str(ctl.get("text", "")).strip() and len(e.history) <= MAX_TURNS:
                        await session.on_typed(str(ctl["text"])[:500])
                    elif ctl.get("type") == "played":      # the browser finished playing a sentence
                        session.on_played(ctl.get("seq"))
                    elif ctl.get("type") == "hangup":
                        goodbye = True
                        break
                if listener.done() or watcher.done():      # handed over or released: the call is over
                    break
        finally:
            await session.drain()      # let a closing or transfer line finish before the tasks are stopped
            if hasattr(speech, "close"):
                speech.close()
            listener.cancel()
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await session.wait()
    except SarvamError as err:
        await ws.send_json({"type": "error", "message": str(err)})
    except WebSocketDisconnect:
        pass
    finally:
        if goodbye or e.ended:
            with call_lock(call_id):
                e.hangup()
        else:
            _hang_up_if_nobody_returns(call_id)


def _phone_line_off() -> bool:
    """On the hosted site, no Twilio key means no phone line: nothing could tell Twilio from a stranger spending our speech credits."""
    return bool(os.environ.get("VERCEL")) and not os.environ.get("TWILIO_AUTH_TOKEN")


@app.post("/telephony/twilio/voice")
async def twilio_voice(request: Request):
    """Twilio webhook for an inbound call: answer with TwiML that streams the audio to us."""
    from fastapi.responses import Response

    from haanji.voice.telephony import twiml, valid_signature
    if _phone_line_off():
        raise HTTPException(503, "no phone line on this site")
    form = {k: str(v) for k, v in (await request.form()).items()}
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if token:
        host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        url = f"https://{host}{request.url.path}"
        if not valid_signature(token, url, form, request.headers.get("x-twilio-signature", "")):
            raise HTTPException(403, "bad signature")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    from haanji.voice.telephony import caller_number, mobile_from_e164, stream_token
    caller = reach = caller_number(form)
    demo = os.environ.get("HAANJI_PHONE_DEMO_CUSTOMER", "")
    if demo.isdigit() and rt.bank.cif_for_mobile(mobile_from_e164(caller) or "") is None:
        # Demo only: a real phone that is not in the simulated bank plays the chosen demo customer. The caller must
        # still pass verification with that customer's digits and the keypad code; the gate is unchanged.
        customers = list(rt.bank._customers.values())
        caller = "+91" + customers[int(demo) % len(customers)]["mobile"]
    return Response(twiml(f"wss://{host}/telephony/twilio/stream", caller,
                          stream_token(token) if token else "", reach=reach), media_type="text/xml")


_WHISPERS: dict[str, str] = {}      # one-use summaries the customer-care agent hears before a transfer connects


def add_whisper(summary: str) -> str:
    import secrets
    wid = secrets.token_urlsafe(12)
    if len(_WHISPERS) > 200:
        _WHISPERS.clear()
    _WHISPERS[wid] = summary
    return wid


@app.post("/telephony/twilio/whisper/{wid}")
async def twilio_whisper(wid: str, request: Request):
    """Twilio fetches this when the care number answers a transfer: the agent hears who is calling and why."""
    from fastapi.responses import Response

    from haanji.voice.telephony import valid_signature, whisper_twiml
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if token:
        form = {k: str(v) for k, v in (await request.form()).items()}
        host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        if not valid_signature(token, f"https://{host}{request.url.path}", form,
                               request.headers.get("x-twilio-signature", "")):
            raise HTTPException(403, "bad signature")
    summary = _WHISPERS.pop(wid, None)
    if summary is None:
        raise HTTPException(404, "unknown transfer")
    return Response(whisper_twiml(summary), media_type="text/xml")


_TRANSFERS: dict[str, dict] = {}     # transfers now ringing: which call, its language, and the apology once it is recorded


def _remember_transfer(call_id: str, lang: str) -> str:
    import secrets
    tid = secrets.token_urlsafe(16)
    while len(_TRANSFERS) >= 200:
        _TRANSFERS.pop(next(iter(_TRANSFERS)))
    _TRANSFERS[tid] = {"call_id": call_id, "lang": lang}
    return tid


@app.post("/telephony/twilio/after/{tid}")
async def twilio_after(tid: str, request: Request):
    """Twilio asks this once a transfer is over. Nobody answered: the caller hears so in their own language, and the desk
    shows that a call back is needed. The two did talk: the call ends without another word."""
    import asyncio

    from haanji.dialogue.templates import say
    from haanji.voice.telephony import after_transfer_twiml, valid_signature, was_answered
    form = {k: str(v) for k, v in (await request.form()).items()}
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if token and not valid_signature(token, f"https://{host}{request.url.path}", form, request.headers.get("x-twilio-signature", "")):
        raise HTTPException(403, "bad signature")
    t = _TRANSFERS.get(tid)
    if t is None:
        raise HTTPException(404, "unknown transfer")
    answered = was_answered(form)
    if not t.get("told"):                             # Twilio may ask twice; the call has one result
        t["told"] = True
        await asyncio.to_thread(rt.ledger.append, "transfer_result", {"call_id": t["call_id"], "answered": answered, "status": form.get("DialCallStatus", "")[:20]})
    if answered:
        return Response(after_transfer_twiml(True), media_type="text/xml")
    lang, url = t["lang"], ""
    try:
        got = await asyncio.wait_for(asyncio.to_thread(turn_voice.synthesize, say("care_busy", lang), lang), 6)
        t["audio"], url = base64.b64decode(got.audio_b64), f"https://{host}/telephony/twilio/sorry/{tid}"
        t["type"] = "audio/mpeg" if got.codec == "mp3" else f"audio/{got.codec}"
    except Exception:  # noqa: BLE001 - no recording in time: Twilio's own voice says it
        pass
    spoken = lang if lang in ("en", "hi") else "hi"      # Twilio's voices for certain: English and Hindi
    return Response(after_transfer_twiml(False, say("care_busy", spoken), spoken, url), media_type="text/xml")


@app.get("/telephony/twilio/sorry/{tid}")
def twilio_sorry(tid: str):
    """The recorded apology Twilio plays. One fixed sentence with nothing of the caller in it, behind an unguessable name."""
    t = _TRANSFERS.get(tid) or {}
    if "audio" not in t:
        raise HTTPException(404, "no recording")
    return Response(t["audio"], media_type=t["type"], headers={"Cache-Control": "no-store"})


chats = whatsapp.Chats()


@app.post("/telephony/twilio/whatsapp")
async def twilio_whatsapp(request: Request):
    """Twilio webhook for a WhatsApp message or voice note. Without a Twilio key there is no WhatsApp line at all."""
    import asyncio

    from haanji.voice.telephony import valid_signature
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if not token:
        raise HTTPException(503, "no WhatsApp line on this site")
    form = {k: str(v) for k, v in (await request.form()).items()}
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    if not valid_signature(token, f"https://{host}{request.url.path}", form, request.headers.get("x-twilio-signature", "")):
        raise HTTPException(403, "bad signature")
    number = re.fullmatch(r"whatsapp:(\+\d{8,15})", form.get("From", ""))
    if not number:
        raise HTTPException(400, "not a WhatsApp message")
    sid = form.get("MessageSid", "")
    if not chats.first_time(sid):
        return Response(chats.answer(sid) or whatsapp.twiml(), media_type="text/xml")
    if not chats.admit(number[1]):
        return Response(whatsapp.twiml(), media_type="text/xml")
    kind = form.get("MediaContentType0", "") if form.get("NumMedia", "0") != "0" else ""
    text, sound = await asyncio.to_thread(_whatsapp_turn, number[1], form.get("Body", ""), kind,
                                          lambda: whatsapp.fetch_note(form.get("MediaUrl0", "")))
    out = whatsapp.twiml(text, f"https://{host}/telephony/whatsapp/voice/{chats.keep_voice(*sound)}" if sound else None)
    chats.answered(sid, out)
    return Response(out, media_type="text/xml")


def _whatsapp_chat(number: str) -> tuple[CallEngine, Reply | None]:
    """The chat this number is on, or a new one with its welcome."""
    from haanji.voice.telephony import mobile_from_e164
    e = calls.get(chats.call_of.get(number, ""))
    if e and not e.ended and len(e.history) <= MAX_TURNS:
        return e, None
    mobile, demo = mobile_from_e164(number), os.environ.get("HAANJI_PHONE_DEMO_CUSTOMER", "")
    if demo.isdigit() and rt.bank.cif_for_mobile(mobile or "") is None:
        customers = list(rt.bank._customers.values())      # demo only, as on the phone line: the check stays the same
        mobile = customers[int(demo) % len(customers)]["mobile"]
    line = f"phone:+91{mobile}" if mobile else f"phone:{number}"      # shares its failed checks with the phone line
    e = rt.new_call(mobile, bank=rt.bank_for(line), callers=(line,), texts=False, card_changes=False)
    e.chat, e.can_connect = True, False
    with _lock:
        calls[e.s.call_id] = e
        chats.call_of[number] = e.s.call_id
    rt.book.open(e.s.call_id, None, "whatsapp")
    return e, e.greet("en")


def _whatsapp_turn(number: str, body: str, kind: str, fetch) -> tuple[str, tuple[bytes, str] | None]:
    """One message, whoever carried it (Twilio or Meta): the words of the reply, and its sound when a voice note was sent."""
    said, hint, spoken = body.strip()[:500], None, False
    if kind.startswith("audio/"):
        spoken, note = True, fetch()
        said, hint = whatsapp.listen(turn_voice, note, kind) if note else ("", None)
    with _lock:
        started = chats.call_of.get(number, "")
    with call_lock(started or number):
        e, welcome = _whatsapp_chat(number)
        call_seen[e.s.call_id] = time.time()
        if said and welcome and whatsapp.is_hello(said):
            r = welcome
        elif said:
            r = e.handle(said, lang_hint=hint)
        else:
            r = e._r("chat_not_heard" if spoken else "chat_only_words", "CLARIFY")
    text = r.text if welcome is None or r is welcome else f"{welcome.text}\n\n{r.text}"
    return text, whatsapp.speak(turn_voice, r.speak, r.lang) if spoken else None


@app.get("/telephony/meta/whatsapp")
def meta_whatsapp_check(request: Request):
    """Meta asks once, when the address is saved, whether it is ours: the agreed word is answered with Meta's number."""
    q, meta = request.query_params, whatsapp.Meta.from_env()
    if not meta:
        raise HTTPException(503, "no WhatsApp line on this site")
    if q.get("hub.mode") != "subscribe" or not hmac.compare_digest(q.get("hub.verify_token", "").encode(), meta.verify.encode()):
        raise HTTPException(403, "wrong verify token")
    return Response(q.get("hub.challenge", ""), media_type="text/plain")


_meta_jobs: set = set()             # keeps a running reply from being thrown away half-way


@app.post("/telephony/meta/whatsapp")
async def meta_whatsapp(request: Request):
    """WhatsApp messages straight from Meta. Meta gets its 200 at once; the reply is sent when it is ready."""
    import asyncio
    meta = whatsapp.Meta.from_env()
    if not meta:
        raise HTTPException(503, "no WhatsApp line on this site")
    raw = await request.body()
    if not meta.signed(raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(403, "bad signature")
    for m in meta.messages(raw):
        if chats.first_time(m["id"]) and chats.admit(m["number"]):
            job = asyncio.create_task(asyncio.to_thread(_meta_reply, meta, m))
            _meta_jobs.add(job)
            job.add_done_callback(_meta_jobs.discard)
    return {"ok": True}


def _meta_reply(meta: whatsapp.Meta, m: dict) -> None:
    rt.ledger.begin_batch()                 # this runs after the request has ended, so it writes its own events
    try:
        text, sound = _whatsapp_turn(m["number"], m["text"], m["kind"], lambda: meta.fetch(m["media"]))
        meta.send_text(m["number"], text)
        if sound:
            meta.send_voice(m["number"], *sound)
    except Exception as err:                # noqa: BLE001 - never the number or the words in a log
        log.warning("whatsapp reply not sent: %s: %s", type(err).__name__, err if isinstance(err, whatsapp.MetaError) else "")
    finally:
        rt.ledger.end_batch()


@app.get("/telephony/whatsapp/voice/{name}")
def whatsapp_voice(name: str):
    """One voice reply, for Twilio to collect: a long random name that stops working after ten minutes."""
    found = chats.voice(name)
    if not found:
        raise HTTPException(404, "no such voice reply")
    return Response(found[0], media_type=found[1], headers={"cache-control": "no-store"})


def _twilio_settings() -> tuple[str, str, str] | None:
    sid, tok, frm = (os.environ.get(k, "") for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    return (sid, tok, frm) if sid and tok and frm else None


def _phone_sms_sender():
    """Texts one-time codes through Twilio when it is configured (HAANJI_PHONE_SMS=0 keeps them simulated)."""
    cfg = _twilio_settings()
    if not cfg or os.environ.get("HAANJI_PHONE_SMS", "1") == "0":
        return None
    from haanji.voice.telephony import send_sms
    return lambda to, body: send_sms(*cfg, to, body)


@app.websocket("/telephony/twilio/stream")
async def twilio_stream(ws: WebSocket):
    import asyncio

    from haanji.voice.ears import Ear
    from haanji.voice.stream import VAD_PHONE, StreamSession, SttSupervisor, watch_caller
    from haanji.voice.telephony import STT_FORMAT, TTS_FORMAT, TwilioBridge, mobile_from_e164
    await ws.accept()
    if _phone_line_off():
        await ws.close(code=4401)
        return
    ip = _ws_ip(ws)
    if not ws_admit(ip):
        await ws.close(code=4429)
        return
    try:
        await _twilio(ws)
    finally:
        ws_release(ip)


async def _twilio(ws: WebSocket):
    import asyncio

    from haanji.voice.near import GAP_PHONE_DB, NearVoice
    from haanji.voice.ears import Ear
    from haanji.voice.stream import VAD_PHONE, StreamSession, SttSupervisor, watch_caller
    from haanji.voice.telephony import (LAST_WORDS_S, STT_FORMAT, TTS_FORMAT, TwilioBridge, mobile_from_e164, mulaw8k_to_pcm16k,
                                        valid_stream_token)
    if not voice.enabled:
        await ws.close(code=4503)
        return

    async def hangup():
        with contextlib.suppress(Exception):
            await ws.close()
    call_sid = {"v": ""}

    async def to_care(summary: str):
        """Ring the customer-care number (HAANJI_CARE_NUMBER) and put the caller through, with a whisper first."""
        from haanji.voice.telephony import transfer_call
        cfg, care = _twilio_settings(), os.environ.get("HAANJI_CARE_NUMBER", "")
        host = ws.headers.get("x-forwarded-host") or ws.headers.get("host", "")
        wid = add_whisper(summary or "a caller asked for help")
        after = {"after_url": f"https://{host}/telephony/twilio/after/{_remember_transfer(e.s.call_id, e.lang)}"} if e else {}
        await asyncio.to_thread(transfer_call, cfg[0], cfg[1], call_sid["v"], care=care, caller_id=cfg[2],
                                whisper_url=f"https://{host}/telephony/twilio/whisper/{wid}", **after)
        if e:
            rt.ledger.append("transfer_dialed", {"call_id": e.s.call_id})
    live_transfer = bool(_twilio_settings() and os.environ.get("HAANJI_CARE_NUMBER"))
    bridge = TwilioBridge(ws.send_json, hangup, transfer=to_care if live_transfer else None)
    e = None
    try:
        # wait for Twilio's "start" message, which carries the stream id and the caller number
        while bridge.stream_sid is None:
            m = json.loads(await ws.receive_text())
            if m.get("event") == "start":
                bridge.stream_sid = m["start"]["streamSid"]
                call_sid["v"] = m["start"].get("callSid", "")
                params = m["start"].get("customParameters") or {}
                caller = params.get("from", "")
                secret = os.environ.get("TWILIO_AUTH_TOKEN", "")
                if secret and not valid_stream_token(secret, params.get("token", "")):
                    await ws.close(code=4401)      # not a stream our webhook set up
                    return
        reach = params.get("reach", "")
        reach = reach if re.fullmatch(r"\+\d{8,15}", reach) else ""
        rt.sms_sender = rt.sms_sender or _phone_sms_sender()
        with _lock:
            line = f"phone:{caller}" if caller else None
            e = rt.new_call(mobile_from_e164(caller), bank=rt.bank_for(line), callers=(line,) if line else (), texts="phone" if reach and rt.sms_sender and phone_details() else False)
            calls[e.s.call_id] = e
        e.can_connect = live_transfer
        await asyncio.to_thread(rt.book.open, e.s.call_id, None, "phone")
        if reach:
            rt.sms_route[e.s.call_id] = reach        # one-time codes and details are texted to the phone on the line
        speech = _with_spare(for_call(voice), e.s.call_id)
        session = StreamSession(e, speech, bridge.send, rt.ledger, tts_format=TTS_FORMAT, min_words=2,   # noisy line
                                lock=call_lock(e.s.call_id), turn_model=_turn_model(), tape=CallTape(recordings, e))
        bridge.playing = lambda: session.speaking
        ear = SttSupervisor(lambda: Ear(voice.key, VAD_PHONE, **STT_FORMAT), session,
                            bytes_per_s=32000)
        near = NearVoice(GAP_PHONE_DB) if os.environ.get("HAANJI_NEAR_VOICE", "1") != "0" else bytes
        await session.greet("en")                  # the welcome is in English; every answer follows the caller's language
        listener = asyncio.create_task(ear.run())
        watcher = asyncio.create_task(watch_caller(session, AWAY_PHONE_S))
        try:
            ended_at = None
            # Once the call has ended the line stays open: the bridge closes it, or moves it to a person, after the last
            # sentence has played. Leaving this loop would cut that sentence off and drop the caller before the transfer.
            while e.ended or not (listener.done() or watcher.done()):
                m = json.loads(await ws.receive_text())
                ev = m.get("event")
                if e.ended:
                    ended_at = ended_at or time.monotonic()
                    if time.monotonic() - ended_at > LAST_WORDS_S + 15:      # nothing closed it: never hold a line open
                        break
                if ev == "media":
                    if e.ended:
                        continue                       # nothing the caller says now may interrupt the closing sentence
                    pcm16 = mulaw8k_to_pcm16k(base64.b64decode(m["media"]["payload"]))
                    if pcm16 := near(pcm16):            # other voices around the phone become silence
                        session.feed(pcm16)
                        await ear.send_audio(pcm16)
                elif ev == "dtmf":
                    code = bridge.digit(m["dtmf"]["digit"])
                    if code:
                        session.on_keypad(code)
                elif ev == "mark":                         # Twilio: that audio has played
                    done = bridge.played(m.get("mark"))
                    if done is not None:
                        session.on_played(done)
                elif ev == "stop":
                    break
        finally:
            await session.drain()      # let a closing or transfer line finish before the tasks are stopped
            if hasattr(speech, "close"):
                speech.close()
            listener.cancel()
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await session.wait()
    except (WebSocketDisconnect, SarvamError, RuntimeError):
        pass
    finally:
        if e:
            with call_lock(e.s.call_id):
                e.hangup()


@app.get("/api/calls/{call_id}/filler")
def filler(call_id: str, x_haanji_state: str | None = Header(None)):
    """Short acknowledgement in the caller's current language, played if a lookup takes a moment."""
    from haanji.dialogue.templates import say
    e = _call(call_id, x_haanji_state)
    return {"text": say("filler", e.lang), "lang": e.lang}


class Metric(BaseModel):
    name: str = Field(pattern="^(barge_in_stop_ms|filler_played)$")
    value: float = Field(ge=0, le=60000)


@app.post("/api/calls/{call_id}/metrics")
def metric(call_id: str, m: Metric, x_haanji_state: str | None = Header(None)):
    """Client-side voice timings (e.g. how fast playback stopped when the caller interrupted)."""
    _call(call_id, x_haanji_state)
    rt.ledger.append("voice_metric", {"call_id": call_id, "name": m.name, "value": round(m.value, 1)})
    return {"ok": True}


@app.post("/api/tts")
def tts_only(request: Request, body: Say, lang: str = "hinglish", slow: bool = False, calm: bool = False, call: str | None = None, tape: bool = True,
             x_haanji_state: str | None = Header(None)):
    """Speak a reply with the server voice (used for the greeting and keypad turns)."""
    if not turn_voice.enabled:
        raise HTTPException(503, "server voice not configured")
    _limit(request)
    try:
        t = turn_voice.synthesize(body.text, lang, **_turn_first(call or ""), **({"pace": p} if (p := pace_for(lang, slow, calm)) else {}))
    except SarvamError as err:
        raise HTTPException(502, str(err)) from err
    if call and x_haanji_state and call in calls:          # the rest of a reply on the call page: part of its recording
        _own_call(call, x_haanji_state)
        if tape:
            CallTape(recordings, calls[call]).said(base64.b64decode(t.audio_b64 or ""), t.codec)
        _spoken_by(call, t, body.text)
    return {"audio_b64": t.audio_b64, "audio_codec": t.codec, "ms": round(t.ms)}


@app.get("/api/analytics")
def analytics(request: Request):
    """Containment, transfers, unresolved needs, friction, languages, security and latency."""
    from haanji.ledger.analytics import compute
    _admin(request)
    out = compute(rt.ledger.events())
    out["ledger_chain_ok"] = rt.ledger.verify()[0]
    return out


class DeskAction(BaseModel):
    agent: str = Field("agent", max_length=40)
    note: str = Field("", max_length=300)


@app.get("/api/desk/queue")
def desk_queue(request: Request):
    """Transferred calls with the context packet, most urgent first. Staff only."""
    from haanji import desk
    _desk_staff(request)
    events = rt.ledger.events()
    items = desk.spoken(desk.queue(events), rt.book.only_typed())
    return {"stats": desk.stats(items), "items": items, "cost": _spending(events), "supervisor": _is_staff(request),
            "can_summarise": call_summary.shared().enabled}


_spent: list = [0.0, None]


def _spending(events: list[dict]) -> dict:
    """Worked out at most twice a minute: the desk asks every few seconds."""
    from haanji import desk
    if _spent[1] is None or time.monotonic() - _spent[0] > 30:
        _spent[:] = [time.monotonic(), desk.spending(events)]
    return _spent[1]


def _summary_of(call_id: str) -> dict:
    known = [str(c.get("name", "")).split()[0] for c in rt.bank._customers.values() if c.get("name")]
    return {"summary": call_summary.shared().make(rt.ledger, call_id, rt.ledger.call(call_id)[0], known)}


@app.post("/api/desk/{call_id}/summary")
def desk_summary(request: Request, call_id: str):
    """The AI summary of a call that was handed over, written once and kept with the call. Only calls on the desk."""
    _desk_staff(request)
    _limit(request, 60, "summaries")
    if not any(e["event"] == "handoff" for e in rt.ledger.call(call_id)[0]):
        raise HTTPException(404, "no such transfer")
    return _summary_of(call_id)


@app.post("/api/desk/{call_id}/{action}")
def desk_act(request: Request, call_id: str, action: str, body: DeskAction):
    from haanji import desk
    _desk_staff(request)
    try:
        return desk.record(rt.ledger, desk.queue(rt.ledger.events()), call_id, action, body.agent, body.note)
    except LookupError as err:
        raise HTTPException(404, str(err)) from err
    except ValueError as err:
        raise HTTPException(409, str(err)) from err


@app.get("/api/desk/leads")
def desk_leads(request: Request):
    """Consented leads: product, language, preferred time and a masked reference. Staff only."""
    from haanji import desk
    _desk_staff(request)
    return {"leads": desk.leads(rt.ledger.events())}


@app.get("/api/desk/live")
def desk_live(request: Request):
    """Calls in progress right now on this server (supervisor view): no personal data."""
    _desk_staff(request)
    return {"live": [{"call_id": cid, "turns": sum(1 for r, _ in e.history if r == "caller"), "tier": int(e.s.tier),
                      "language": e.lang, "awaiting": e.awaiting}
                     for cid, e in calls.items() if not e.ended]}


class StaffLogin(BaseModel):
    token: str = Field(..., max_length=200)


PIN_TRIES, PIN_LOCK_S = 5, 3600.0
_pin_wrong: list[float] = []            # wrong PINs from anyone: many addresses together get no more tries than one


def _pin_role(said: str) -> str | None:
    """HAANJI_STAFF_PIN signs in a supervisor, HAANJI_AGENT_PIN an agent, who gets the desk and nothing else. Four digits can be guessed, so five wrong ones, from any
    address, switch the PIN off for an hour; the long staff password still works then. Needs one long-lived server."""
    pins = {role: pin for role, name in (("supervisor", "HAANJI_STAFF_PIN"), ("agent", "HAANJI_AGENT_PIN"))
            if (pin := os.environ.get(name, "").strip()).isdigit()}
    if not (said.isdigit() and any(len(said) == len(pin) for pin in pins.values())):
        return None
    now = time.time()
    with _lock:
        _pin_wrong[:] = [t for t in _pin_wrong if now - t < PIN_LOCK_S]
        if len(_pin_wrong) >= PIN_TRIES:
            raise HTTPException(429, "too many wrong PINs: use the staff password, or wait an hour")
        for role, pin in pins.items():             # the same digits for both would sign in the supervisor
            if hmac.compare_digest(said.encode(), pin.encode()):
                return role
        _pin_wrong.append(now)
    return None


@app.post("/api/staff/login")
def staff_login(body: StaffLogin, request: Request, response: Response):
    """The staff password goes in the body once and comes back as a signed cookie, so it is never part of an address."""
    _limit(request, 5, "sign-in tries")
    want = os.environ.get("HAANJI_ADMIN_TOKEN")
    role = "supervisor"
    if want and not hmac.compare_digest(body.token.encode(), want.encode()):
        role = _pin_role(body.token.strip())
        if role is None:
            raise HTTPException(401, "wrong staff password or PIN")
    if want:
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(STAFF_COOKIE, _staff_pass(int(time.time()) + STAFF_S, want, role), max_age=STAFF_S, httponly=True,
                            secure=secure, samesite="strict", path="/")
    return {"ok": True, "role": role}


@app.post("/api/staff/logout")
def staff_logout(response: Response):
    response.delete_cookie(STAFF_COOKIE, path="/")
    return {"ok": True}


@app.get("/staff")
def staff_page():
    return FileResponse(FRONTEND / "staff.html")


def _staff_file(name: str, request: Request):
    if not (_is_staff(request) or (name == "desk" and _is_agent(request))):
        return RedirectResponse(f"/staff?next=/{name}", status_code=303)
    return FileResponse(FRONTEND / f"{name}.html", headers={"Cache-Control": "no-store"})


@app.get("/desk")
def desk_page(request: Request):
    return _staff_file("desk", request)


@app.get("/dashboard")
def dashboard(request: Request):
    return _staff_file("dashboard", request)


def _own_call(call_id: str, state: str | None) -> None:
    """Only someone holding a call's encrypted state may read its record: knowing (or guessing) a call id is not enough."""
    if not state:
        raise HTTPException(401, "call state required")
    try:
        load_state(rt, state, call_id)
    except StateError as err:
        raise HTTPException(403, str(err)) from err


@app.get("/api/calls/{call_id}/ledger")
def ledger(call_id: str, x_haanji_state: str | None = Header(None)):
    """A call's own audit trail."""
    _own_call(call_id, x_haanji_state)
    return {"events": rt.ledger.events(call_id), "chain_ok": rt.ledger.verify()[0],
            "encrypted_at_rest": rt.ledger.encrypted}


@app.get("/api/calls/{call_id}/receipt")
def receipt(call_id: str, x_haanji_state: str | None = Header(None)):
    """What happened in this call, read from its ledger."""
    from haanji.receipt import build
    _own_call(call_id, x_haanji_state)
    events, intact = rt.ledger.call(call_id)
    return build(events, intact and _chain_ok())


@app.get("/api/calls/{call_id}/record")
def live_record(call_id: str, x_haanji_state: str | None = Header(None)):
    """The record of the call in progress, as it grows. This call's own rows are checked each time; the whole chain, which
    reads every record there is, at most twice a minute."""
    _own_call(call_id, x_haanji_state)
    events, intact = rt.ledger.call(call_id)
    rec = call_record.build(events, intact and _chain_ok())
    recordings.attach(call_id, rec["steps"])
    add_scripts(rec["steps"])
    return {**rec, "encrypted_at_rest": rt.ledger.encrypted}


def _clip(call_id: str, clip: str) -> Response:
    found = recordings.read(call_id, clip)
    if not found:
        raise HTTPException(404, "no such recording")
    return Response(found[0], media_type=found[1], headers={"Cache-Control": "private, no-store"})


@app.get("/api/calls/{call_id}/voice/{clip}")
def live_voice(request: Request, call_id: str, clip: str, x_haanji_state: str | None = Header(None)):
    """One recorded sentence of the call on this page."""
    _limit(request, 240, "recordings")
    _own_call(call_id, x_haanji_state)
    return _clip(call_id, clip)


@app.get("/api/history/{call_id}/voice/{clip}")
def past_voice(request: Request, call_id: str, clip: str, x_haanji_me: str | None = Header(None)):
    """One recorded sentence of a past call: for the browser that made the call, and for staff."""
    _limit(request, 240, "recordings")
    _may_read(request, call_id, x_haanji_me)
    return _clip(call_id, clip)


# ------------------------------------------------------------------ past calls: your own, or all of them for staff
def _reader(request: Request, call_id: str, me: str | None) -> None:
    """A past call opens for the browser that made it, and for staff. Anyone else is told that there is no such call."""
    _limit(request, 90, "record requests")
    _may_read(request, call_id, me)


def _may_read(request: Request, call_id: str, me: str | None) -> None:
    owner = owner_code(me)
    if not _is_staff(request) and not (owner and hmac.compare_digest(rt.book.owner_of(call_id) or "", owner)):
        raise HTTPException(404, "no such call")


@app.get("/api/history")
def history(request: Request, everyone: bool = False, outcome: str | None = None, channel: str | None = None, q: str | None = None,
            before: str | None = None, typed: bool = False, x_haanji_me: str | None = Header(None)):
    """Past calls, newest first: the ones this browser made, or every call (`everyone=true`, staff only). Phone and web calls
    with a voice; calls that were only typed come with `typed=true`, and `typed_calls` says how many this browser has."""
    _limit(request, 90, "record requests")
    staff, owner = _is_staff(request), owner_code(x_haanji_me)
    if everyone and not staff:
        raise HTTPException(401, "staff sign-in required")
    found = {"total": 0, "calls": [], "more": False}
    if everyone or owner:
        found = rt.book.calls(None if everyone else owner, outcome, channel, call_record.search_words((q or "")[:60]), before, typed=typed)
    for c in found["calls"]:
        c["topics"] = [call_record.understood(t) for t in c["topics"]]
        c["actions"] = [{"text": call_record.TOOL_WORDS.get(a["action"], a["action"]), "ref": a["ref"]} for a in c["actions"]]
    return {**found, "typed_calls": len(rt.book.only_typed(owner)) if owner and not everyone else 0, "staff": staff, "store": rt.ledger.backend, "encrypted_at_rest": rt.ledger.encrypted}


@app.post("/api/history/forget")
def forget(request: Request, x_haanji_me: str | None = Header(None)):
    """This browser gives up its calls: they leave its list for good and their voice recordings are deleted. The redacted
    audit records stay, tied to nobody."""
    _limit(request, 90, "record requests")
    owner = owner_code(x_haanji_me)
    if not owner:
        return {"forgotten": 0}
    recordings.forget(rt.book.ids_of(owner))
    return {"forgotten": rt.book.forget(owner)}


@app.get("/api/history/{call_id}")
def past_call(call_id: str, request: Request, x_haanji_me: str | None = Header(None)):
    """One past call: every line of its record in plain words."""
    from haanji.receipt import build
    _reader(request, call_id, x_haanji_me)
    events, intact = rt.ledger.call(call_id)
    if not events:
        raise HTTPException(404, "no such call")
    whole = intact and _chain_ok()
    rec = call_record.build(events, whole)
    after = {e["seq"] for e in events if written_later(e)}      # the staff summary, often hours later: not part of the replay
    rec["steps"] = [s for s in rec["steps"] if s["seq"] not in after]
    recordings.attach(call_id, rec["steps"])
    add_scripts(rec["steps"])
    return {"call_id": call_id, "started_at": events[0]["ts"], **rec, "receipt": build(events, whole),
            "cost": cost.shown(events), "summary": call_summary.stored(events),
            "can_summarise": call_summary.shared().enabled and call_summary.worth_it(events) and call_id not in calls,
            "store": rt.ledger.backend, "encrypted_at_rest": rt.ledger.encrypted}


@app.post("/api/history/{call_id}/summary")
def past_summary(call_id: str, request: Request, x_haanji_me: str | None = Header(None)):
    """A short summary in OpenAI's words, written once per call. It never gets a figure or a name, and may write none."""
    _reader(request, call_id, x_haanji_me)
    return _summary_of(call_id)


# ------------------------------------------------------------------ inside a call, for engineers (supervisors only)
@app.get("/engineer")
def engineer_page(request: Request):
    return _staff_file("engineer", request)


# ------------------------------------------------------------------ the knowledge base grows (supervisors only)
_learning: list = []


def _knowledge():
    """Made when the server starts, so that approved cards are in use from the first call."""
    from haanji.kb.learn import Knowledge
    with _lock:
        if not _learning or _learning[0].ledger is not rt.ledger:
            _learning[:] = [Knowledge(rt.ledger, rt.kb, lambda: [str(c.get("name", "")).split()[0] for c in rt.bank._customers.values() if c.get("name")])]
        return _learning[0]


class NewQuestion(BaseModel):
    question: str = Field(max_length=200)


@app.get("/knowledge")
def knowledge_page(request: Request):
    return _staff_file("knowledge", request)


@app.get("/api/knowledge")
def knowledge_state(request: Request):
    """Unanswered questions, drafts and the cards that came from them."""
    _admin(request)
    return _knowledge().state()


def _learn(request: Request, what):
    from haanji.kb.learn import Refused
    _admin(request)
    _limit(request, 30, "knowledge requests")
    try:
        return what(_knowledge())
    except Refused as err:
        raise HTTPException(409, str(err)) from err


@app.post("/api/knowledge/sort")
def knowledge_sort(request: Request):
    return _learn(request, lambda k: k.sort())


@app.post("/api/knowledge/draft")
def knowledge_draft(request: Request, body: NewQuestion):
    """Write a card for one question from the bank's documents. It is not in use until a supervisor approves it."""
    return _learn(request, lambda k: k.draft(k.add(body.question)))


@app.post("/api/knowledge/{key}/approve")
def knowledge_approve(request: Request, key: str):
    return _learn(request, lambda k: k.approve(key))


@app.post("/api/knowledge/{key}/discard")
def knowledge_discard(request: Request, key: str):
    return _learn(request, lambda k: k.discard(key))


@app.get("/api/trace")
def trace_list(request: Request):
    """The newest calls with a voice in them, to choose one. A typed call still opens by its number."""
    _admin(request)
    _limit(request, 90, "trace requests")
    found = rt.book.calls(None, limit=30, typed=False)["calls"]
    return {"calls": [{**{k: c[k] for k in ("call_id", "started_at", "seconds", "language", "mode", "channel", "turns", "outcome", "reply_ms")},
                       "topics": [call_record.understood(t) for t in c["topics"]]} for c in found]}


@app.get("/api/trace/{call_id}")
def trace_one(call_id: str, request: Request):
    """Every step of one call: which model, how long, how much, and what the Policy Gate decided."""
    from haanji.ledger import trace
    _admin(request)
    _limit(request, 90, "trace requests")
    events, intact = rt.ledger.call(call_id)
    if not events:
        raise HTTPException(404, "no such call")
    return {"call_id": call_id, "started_at": events[0]["ts"], "records": len(events), "intact": intact,
            "live": call_id in calls and not calls[call_id].ended, **trace.build(events)}


@app.get("/api/trace/{call_id}/otlp")
def trace_otlp(call_id: str, request: Request):
    """The same call as an OpenTelemetry trace (OTLP JSON), for Jaeger or Grafana. No spoken word is in it."""
    from haanji.ledger import trace
    _admin(request)
    _limit(request, 90, "trace requests")
    events, _ = rt.ledger.call(call_id)
    if not events:
        raise HTTPException(404, "no such call")
    return trace.otlp(events)


@app.get("/api/history/{call_id}/sealed")
def sealed(call_id: str, request: Request, x_haanji_me: str | None = Header(None)):
    """The rows of one call exactly as the database holds them, so that a browser can recompute every seal itself. The content
    stays encrypted: without the server's key it is noise. A server that stores readable rows (a laptop without keys) refuses."""
    _reader(request, call_id, x_haanji_me)
    rows = rt.ledger.sealed_rows(call_id)
    if not rows or any(not r[3].startswith("enc:") for r in rows):
        raise HTTPException(409, "records are not encrypted on this server")
    return {"call_id": call_id, "rows": [dict(zip(("seq", "ts", "event", "payload", "prev_hash", "hash"), r)) for r in rows],
            "seal": "SHA-256 of prev_hash, ts, call_id, event and payload, joined by the character U+001F"}


@app.get("/api/specialists")
def specialist_list():
    from haanji.dialogue.specialists import directory
    return directory()


STAFF_COOKIE, STAFF_S = "haanji_staff", 8 * 3600


def _staff_pass(expires: int, secret: str, role: str = "supervisor") -> str:
    """The role is part of what is signed, so an agent's cookie can't be turned into a supervisor's."""
    what = "staff" if role == "supervisor" else role
    return f"{expires}.{hmac.new(secret.encode(), f'{what}|{expires}'.encode(), 'sha256').hexdigest()}"


def _cookie_role(request: Request, role: str) -> bool:
    want, got = os.environ.get("HAANJI_ADMIN_TOKEN", ""), request.cookies.get(STAFF_COOKIE, "")
    expires = got.split(".", 1)[0]
    return bool(want) and expires.isdigit() and int(expires) > time.time() and hmac.compare_digest(
        got.encode(), _staff_pass(int(expires), want, role).encode())


def _is_staff(request: Request) -> bool:
    """A supervisor: a signed cookie from the sign-in page, or the header for scripts. Never a token in the address: addresses are
    logged and shared. Without HAANJI_ADMIN_TOKEN (local use) everything is open."""
    want = os.environ.get("HAANJI_ADMIN_TOKEN")
    if not want:
        return True
    if hmac.compare_digest(request.headers.get("x-admin-token", "").encode(), want.encode()):
        return True
    return _cookie_role(request, "supervisor")


def _is_agent(request: Request) -> bool:
    """An agent may work the desk: take, note and close handed-over calls. Not the dashboard, other people's calls or recordings."""
    return bool(os.environ.get("HAANJI_AGENT_PIN", "").strip()) and _cookie_role(request, "agent")


def _desk_staff(request: Request) -> None:
    if not (_is_staff(request) or _is_agent(request)):
        raise HTTPException(401, "staff sign-in required")


def _admin(request: Request) -> None:
    """Analytics show aggregated, redacted data. Set HAANJI_ADMIN_TOKEN to restrict them to staff."""
    if not _is_staff(request):
        raise HTTPException(401, "staff sign-in required")


SITE = FRONTEND.parent / "site"

if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

    @app.get("/call")
    def call_screen():
        return FileResponse(FRONTEND / "index.html")

    @app.get("/calls")
    def past_calls():
        return FileResponse(FRONTEND / "calls.html")

if SITE.exists():
    app.mount("/assets", StaticFiles(directory=SITE / "assets"), name="assets")
    _PAGES = {"/": "index.html", "/specialists": "specialists.html", "/how": "how.html", "/insights": "insights.html", "/trust": "trust.html", "/attack": "attack.html"}

    def _page(name: str):
        return lambda: FileResponse(SITE / name)

    for _route, _file in _PAGES.items():
        app.add_api_route(_route, _page(_file), methods=["GET"], include_in_schema=False)
elif FRONTEND.exists():
    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")
