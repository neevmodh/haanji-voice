"""Streaming voice: caller audio in, partial transcripts, spoken reply out, with barge-in.

Two parts, kept apart so the logic can be tested without a network:

* `SarvamRealtimeStt` is a thin client for Sarvam's realtime speech-to-text WebSocket.
  It turns the provider's events into `("partial", text)` and `("final", text, language)`.
* `StreamSession` runs the call: a final transcript goes through the same `CallEngine`
  (and so the same Policy Gate and ledger) as every other channel, the reply is spoken one
  sentence at a time, and if the caller starts talking again the speech is cancelled at once.

Nothing here decides what is allowed. The session only moves text and audio.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict
from typing import Any

from haanji.dialogue.templates import say as template
from haanji.lang.registry import stt_plan
from haanji.voice.chunking import sentences
from haanji.voice.sarvam import KEYTERMS, SarvamError

STT_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
FILLER_AFTER_S = 0.8        # say "one second" if a turn takes longer than this to answer
MIN_BARGE_CHARS = 3         # a partial shorter than this is noise, not a caller interrupting
MARK_GRACE_S = 1.0          # a lost "played" acknowledgement is given up on this long after its audio should have ended
# bytes of audio per second, to estimate how long a sentence plays (mu-law 8 kHz is exact; mp3 and others ~128 kbit/s)
BYTES_PER_S = {"mulaw": 8000, "mp3": 16000}

Send = Callable[[dict], Awaitable[None]]


class SarvamRealtimeStt:
    """Async context manager around the realtime speech-to-text socket.

    Audio goes in as raw mono PCM (16-bit, 16 kHz) or, for phone lines, mu-law at 8 kHz.
    """

    def __init__(self, api_key: str, *, encoding: str = "linear16", sample_rate: int = 16000,
                 language: str | None = None, silence_ms: int = 700):
        self.key, self.encoding, self.rate = api_key, encoding, sample_rate
        self.language, self.silence_ms = language, silence_ms
        self._ws: Any = None

    def _url(self) -> str:
        from urllib.parse import urlencode
        mode, code = stt_plan(self.language)
        q = {"model": os.environ.get("SARVAM_STT_MODEL", "saaras:v4"),
             "language_code": "auto" if code == "unknown" else code,
             "mode": mode or os.environ.get("SARVAM_STT_MODE", "translit"),
             "stream_type": "fast", "endpointing": "vad", "encoding": self.encoding,
             "sample_rate": self.rate, "silence_duration_ms": self.silence_ms,
             "keyterms": json.dumps(KEYTERMS)}
        return f"{STT_URL}?{urlencode(q)}"

    async def __aenter__(self) -> "SarvamRealtimeStt":
        from websockets.asyncio.client import connect
        try:
            self._ws = await connect(self._url(), additional_headers={"api-subscription-key": self.key},
                                     open_timeout=8, max_size=2**20)
        except Exception as err:  # noqa: BLE001 - network and auth errors alike
            raise SarvamError(f"realtime speech-to-text connect failed: {err}") from err
        return self

    async def __aexit__(self, *exc) -> None:
        if self._ws:
            await self._ws.close()

    async def send_audio(self, pcm: bytes) -> None:
        await self._ws.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(pcm).decode()}))

    async def events(self) -> AsyncIterator[tuple]:
        async for raw in self._ws:
            ev = json.loads(raw)
            kind = ev.get("event") or ev.get("type")
            data = ev.get("data", ev)
            if kind == "transcript.partial":
                yield ("partial", data.get("transcript", ""))
            elif kind == "transcript.final":
                yield ("final", data.get("transcript", ""), data.get("language_code"))
            elif kind == "error":
                raise SarvamError(f"realtime speech-to-text: {data.get('message', 'error')}")


class StreamSession:
    """One call over a streaming channel (browser or phone)."""

    def __init__(self, engine, tts, send: Send, ledger=None, *, clock: Callable[[], float] = time.perf_counter,
                 filler_after: float = FILLER_AFTER_S, tts_format: dict | None = None):
        self.e, self.tts, self.send, self.ledger = engine, tts, send, ledger
        self.tts_format = tts_format or {}      # e.g. {"codec": "mulaw", "sample_rate": 8000} for a phone line
        self.clock, self.filler_after = clock, filler_after
        self._sending = False                  # still sending sentences of a reply
        self._marks: dict[int, float] = {}     # sentence mark -> time its audio should have finished playing
        self._mark_n = 0
        self._play_end = 0.0                   # when everything sent so far should have finished playing
        self._unsent = 0
        self._turn: asyncio.Task | None = None
        self.caller_lang: str | None = None

    # ------------------------------------------------------------------ is HaanJi speaking?
    @property
    def speaking(self) -> bool:
        """True while sentences are being sent, and until the audio has actually played.
        Synthesis is much faster than playback, so "all sent" is not "finished speaking"."""
        now = self.clock()
        for m in [m for m, due in self._marks.items() if due <= now]:   # a lost acknowledgement heals itself
            del self._marks[m]
        return self._sending or bool(self._marks)

    @speaking.setter
    def speaking(self, value: bool) -> None:
        self._sending = bool(value)

    def _track(self, audio_b64: str, codec: str) -> int:
        """Register one sentence of audio as playing. The client or carrier acknowledges it with `on_played`."""
        now = self.clock()
        seconds = (len(audio_b64) * 3 // 4) / BYTES_PER_S.get(codec, 16000)
        self._play_end = max(now, self._play_end) + seconds      # it plays after everything already queued
        self._mark_n += 1
        self._marks[self._mark_n] = self._play_end + MARK_GRACE_S
        return self._mark_n

    def on_played(self, mark) -> None:
        """The audio for `mark` has finished playing ("all": the client's queue is empty)."""
        if mark == "all":
            self._marks.clear()
        elif isinstance(mark, int):
            self._marks.pop(mark, None)

    # ------------------------------------------------------------------ events from the speech model
    async def on_partial(self, text: str) -> None:
        """Caller is talking. If HaanJi is mid-sentence, stop at once."""
        if self.speaking and len(text.strip()) >= MIN_BARGE_CHARS:
            await self.barge_in()

    async def barge_in(self) -> float:
        t0 = self.clock()
        if self._turn and not self._turn.done():
            self._turn.cancel()
        cut = len(self._marks) + self._unsent       # sentences the caller never heard to the end
        self._sending, self._unsent = False, 0
        self._marks.clear()
        self._play_end = t0
        await self.send({"type": "stop"})
        ms = (self.clock() - t0) * 1000
        self._log("voice_metric", {"name": "barge_in_server_ms", "value": round(ms, 1)})
        self._log("voice_metric", {"name": "tts_cancelled", "value": cut})
        return ms

    def on_final(self, text: str, language_code: str | None = None) -> None:
        if not text.strip():
            return
        from haanji.lang.registry import NATIVE_UNDERSTANDING, from_sarvam
        lang = self.caller_lang or from_sarvam(language_code)
        if lang and lang not in ("en", "hi"):
            self.caller_lang = lang
        hint = lang if lang and lang not in NATIVE_UNDERSTANDING else None
        self._start(lambda: self.e.handle(text, lang_hint=hint), heard=text)

    def on_keypad(self, digits: str) -> None:
        """DTMF digits go to the gate only. They are never shown, spoken or logged."""
        self._start(lambda: self.e.keypad(digits), heard=None)

    async def greet(self) -> None:
        r = self.e.greet()
        await self._deliver(r, self.clock())

    async def wait(self) -> None:
        if self._turn:
            try:
                await self._turn
            except asyncio.CancelledError:
                pass

    # ------------------------------------------------------------------ one turn
    def _start(self, work: Callable[[], Any], heard: str | None) -> None:
        if self._turn and not self._turn.done():
            self._turn.cancel()
        self._turn = asyncio.create_task(self._run(work, heard))

    async def _run(self, work, heard: str | None) -> None:
        t0 = self.clock()
        if heard is not None:
            await self.send({"type": "heard", "text": heard})
        job = asyncio.create_task(asyncio.to_thread(work))
        done, _ = await asyncio.wait({job}, timeout=self.filler_after)
        if not done:
            await self._filler()
        reply = await job
        await self._deliver(reply, t0)

    async def _filler(self) -> None:
        text = template("filler", self.e.lang)
        await self._say(text, self.e.lang, tag="filler")
        self._log("voice_metric", {"name": "filler_played", "value": 1})

    async def _deliver(self, r, t0: float) -> None:
        await self.send({"type": "reply", **asdict(r), "tier": int(self.e.s.tier), "awaiting": self.e.awaiting,
                         "ended": self.e.ended, "outcome": self.e.outcome, "source": "SIMULATED_CBS"})
        self._sending = True
        first_ms = None
        parts = sentences(r.speak)
        self._unsent = len(parts)
        try:
            for i, part in enumerate(parts):
                await self._say(part, r.lang, seq=i, track=True)
                self._unsent -= 1
                if first_ms is None:
                    first_ms = (self.clock() - t0) * 1000
                    self._log("latency", {"call_id": self.e.s.call_id, "first_audio_ms": round(first_ms), "streaming": True})
        finally:
            self._sending, self._unsent = False, 0
        if r.end_call:
            await self.send({"type": "ended", "outcome": self.e.outcome})

    async def _say(self, text: str, lang: str, seq: int = 0, tag: str = "reply", track: bool = False) -> None:
        try:
            audio = await asyncio.to_thread(lambda: self.tts.synthesize(text, lang, **self.tts_format))
        except SarvamError:
            await self.send({"type": "audio", "audio_b64": None, "text": text, "tag": tag, "seq": seq})
            return
        mark = self._track(audio.audio_b64, audio.codec) if track and audio.audio_b64 else None
        await self.send({"type": "audio", "audio_b64": audio.audio_b64, "codec": audio.codec, "tag": tag, "seq": seq,
                         "mark": mark})

    def _log(self, kind: str, data: dict) -> None:
        if self.ledger:
            self.ledger.append(kind, {"call_id": self.e.s.call_id, **data})


async def pump(stt: SarvamRealtimeStt, session: StreamSession) -> None:
    """Feed the speech model's events into the session until the socket closes."""
    async for ev in stt.events():
        if ev[0] == "partial":
            await session.on_partial(ev[1])
        else:
            session.on_final(ev[1], ev[2])
