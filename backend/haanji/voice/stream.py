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
import contextlib
import json
import os
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict
from typing import Any

from haanji import turn_trace
from haanji.dialogue.templates import say as template
from haanji.lang.registry import stt_plan
from haanji.voice.chunking import sentences
from haanji.voice.sarvam import KEYTERMS, SarvamError, pace_for
from haanji.voice.turns import classify

STT_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
FILLER_AFTER_S = 0.6        # say "one second" if a turn takes longer than this to answer
RESUME_AFTER_S = 1.4        # HaanJi was cut off but no words followed for this long: it was not a real interruption
# What the speech model is asked to treat as speech, per channel (Sarvam's production guide, noisy phone line stricter).
# The browser waits 500 ms before ending a turn, not the guide's 300 ms, until semantic end-of-turn (#63) lands.
VAD_WEB = {"silence_ms": 500, "min_speech_ms": 120, "threshold": 0.6}
VAD_PHONE = {"silence_ms": 500, "min_speech_ms": 200, "threshold": 0.7}
MARK_GRACE_S = 1.0          # a lost "played" acknowledgement is given up on this long after its audio should have ended
# bytes of audio per second, to estimate how long a sentence plays (mu-law 8 kHz is exact; mp3 and others ~128 kbit/s)
BYTES_PER_S = {"mulaw": 8000, "mp3": 16000, "pcm24": 48000}

Send = Callable[[dict], Awaitable[None]]


def _to_keep(sound: bytearray, codec: str) -> tuple[bytes, str]:
    """Pieces joined into something the recording can store."""
    if codec != "pcm24":
        return bytes(sound), codec
    from haanji.voice.elevenlabs import _wav
    return _wav(bytes(sound[:len(sound) // 2 * 2]), 24000), "wav"


class SarvamRealtimeStt:
    """Async context manager around the realtime speech-to-text socket.

    Audio goes in as raw mono PCM (16-bit, 16 kHz) or, for phone lines, mu-law at 8 kHz.
    """

    def __init__(self, api_key: str, *, encoding: str = "linear16", sample_rate: int = 16000,
                 language: str | None = None, silence_ms: int = 700, min_speech_ms: int | None = None,
                 threshold: float | None = None):
        self.key, self.encoding, self.rate = api_key, encoding, sample_rate
        self.language, self.silence_ms = language, silence_ms
        self.min_speech_ms, self.threshold = min_speech_ms, threshold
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
        if self.min_speech_ms is not None:
            q["min_speech_duration_ms"] = self.min_speech_ms
        if self.threshold is not None:
            q["threshold"] = self.threshold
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

    async def listen_for_any_language(self) -> None:
        await self._ws.send(json.dumps({"event": "config.update", "language_code": "auto"}))

    async def send_audio(self, pcm: bytes) -> None:
        """Raises if the socket is closed; the supervisor catches that and keeps the audio."""
        await self._ws.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(pcm).decode()}))

    async def events(self) -> AsyncIterator[tuple]:
        """("partial", text), ("final", text, language), ("error", message), and last ("closed", close code)."""
        try:
            async for raw in self._ws:
                ev = self._parse(raw)
                if ev:
                    yield ev
        except Exception as err:  # noqa: BLE001 - a dropped connection is a close, not a crash
            yield ("closed", getattr(getattr(err, "rcvd", None), "code", None))
            return
        yield ("closed", getattr(self._ws, "close_code", None))

    @staticmethod
    def _parse(raw) -> tuple | None:
        ev = json.loads(raw)
        kind = ev.get("event") or ev.get("type")
        data = ev.get("data", ev)
        # current format: "text" and "language" at the top level; older: "transcript" and "language_code" under "data"
        words = data.get("transcript") or data.get("text") or ""
        if kind == "transcript.partial":
            return ("partial", words)
        if kind == "transcript.final":
            return ("final", words, data.get("language_code") or data.get("language"))
        if kind == "error":
            return ("error", data.get("message", "error"))   # logged by the supervisor; the call goes on
        return None


def _non_latin(text: str) -> bool:
    """True when most letters are not Latin: the caller's words came back in an Indic script."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and sum(ch.isascii() for ch in letters) < len(letters) / 2


class StreamSession:
    """One call over a streaming channel (browser or phone)."""

    def __init__(self, engine, tts, send: Send, ledger=None, *, clock: Callable[[], float] = time.perf_counter,
                 filler_after: float = FILLER_AFTER_S, tts_format: dict | None = None, min_words: int = 1,
                 resume_after: float = RESUME_AFTER_S, hold: bool = True, turn_model=None, lock=None,
                 tape=None):
        self.tape = tape                        # recordings.CallTape, or None: nothing is recorded
        self.e, self.tts, self.send, self.ledger = engine, tts, send, ledger
        self.tts_format = tts_format or {}      # e.g. {"codec": "mulaw", "sample_rate": 8000} for a phone line
        self.clock, self.filler_after = clock, filler_after
        self._sending = False                  # still sending sentences of a reply
        self._fillers = self._lookups = 0
        self._said_by: dict[str, int] = {}     # characters of this reply, by the voice that said them
        self.show_timing = False                # the call page shows how long each reply took; a phone line has no page
        self.piece_codec = "mulaw" if (tts_format or {}).get("codec") == "mulaw" else None   # "pcm24": a page that can play pieces
        self._sound_at: tuple[float, float] | None = None      # when the first sound of this reply was sent
        self._open_with = None                 # the reply that may start with a short "haan ji"
        self._marks: dict[int, float] = {}     # sentence mark -> time its audio should have finished playing
        self._mark_n = 0
        self._play_end = 0.0                   # when everything sent so far should have finished playing
        self.min_words = min_words             # real words needed to interrupt: 1 in the browser, 2 on the phone
        self.resume_after = resume_after
        self._parts_left: list[str] = []       # sentences of the current reply not yet sent
        self._mark_text: dict[int, str] = {}   # sentence mark -> its text (to say it again after a false alarm)
        self._spoken: list[str] = []           # the last few sentences said, to recognise HaanJi's own echo
        self._cut: tuple[list[str], str] | None = None
        self._resume_task: asyncio.Task | None = None
        self._last_partial = 0.0
        self._stt_partial = self._stt_tail_ms = self._word_at = None
        self._ignored = False                  # a backchannel or echo was already counted for this utterance
        self._reply_lang = "en"
        self._delivering = 0                   # replies being sent right now (a closing reply must finish)
        self.activity = 0                      # counts caller sounds, so the away timer can tell they spoke
        self._turn: asyncio.Task | None = None
        self.lock = lock                       # the call's lock, shared with the REST endpoints
        self.hold = hold                       # wait briefly after a final that ends mid-thought (voice/turns.is_unfinished)
        self.turn_model = turn_model           # optional Smart Turn model; None by default
        self.pcm = b""                         # the last seconds of caller audio, for the turn model
        self.on_stt_down: Callable[[], Any] | None = None   # the web page can go on turn by turn; a phone line cannot
        self._held: tuple[str, str | None] | None = None
        self._hold_task: asyncio.Task | None = None

    # ------------------------------------------------------------------ is HaanJi speaking?
    @property
    def speaking(self) -> bool:
        """True while sentences are being sent, and until the audio has actually played.
        Synthesis is much faster than playback, so "all sent" is not "finished speaking"."""
        now = self.clock()
        for m in [m for m, due in self._marks.items() if due <= now]:   # a lost acknowledgement heals itself
            del self._marks[m]
            self._mark_text.pop(m, None)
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
            self._mark_text.clear()
        elif isinstance(mark, int):
            self._marks.pop(mark, None)
            self._mark_text.pop(mark, None)

    # ------------------------------------------------------------------ events from the speech model
    async def on_partial(self, text: str) -> None:
        """Caller is talking. If HaanJi is mid-sentence and it is a real interruption, stop at once.
        "haan" and "hmm" (the caller is listening), noise and HaanJi's own voice coming back do not stop it."""
        if text.strip():
            self.activity += 1
            self._last_partial = self._stt_partial = time.monotonic()
            if self.tape:
                self.tape.talking()
        if not self.speaking:
            return
        verdict = classify(text, " ".join(self._spoken), self.min_words)
        if verdict == "interrupt":
            await self.barge_in()
        elif verdict in ("backchannel", "echo") and not self._ignored:
            self._ignored = True            # once per utterance, partials repeat
            self._log("voice_metric", {"name": "backchannel_ignored" if verdict == "backchannel" else "echo_dropped",
                                       "value": 1})

    async def barge_in(self) -> float:
        t0 = self.clock()
        if self._turn and not self._turn.done():
            self._turn.cancel()
        unheard = [self._mark_text[m] for m in sorted(self._marks) if m in self._mark_text] + self._parts_left
        cut = len(self._marks) + len(self._parts_left)       # sentences the caller never heard to the end
        self._sending, self._parts_left, self._ignored = False, [], False
        self._marks.clear()
        self._mark_text.clear()
        self._play_end = t0
        if unheard:       # if no words follow, it was a false alarm and HaanJi carries on
            self._cut = (unheard, self._reply_lang)
            if self._resume_task and not self._resume_task.done():
                self._resume_task.cancel()
            self._resume_task = asyncio.create_task(self._resume_if_quiet())
        await self.send({"type": "stop"})
        ms = (self.clock() - t0) * 1000
        self._log("voice_metric", {"name": "barge_in_server_ms", "value": round(ms, 1)})
        self._log("voice_metric", {"name": "tts_cancelled", "value": cut})
        return ms

    def on_final(self, text: str, language_code: str | None = None) -> None:
        if not text.strip():
            return
        self._stt_tail_ms = ((time.monotonic() - self._stt_partial) * 1000
                             if self._stt_partial is not None else None)
        self._word_at = self._stt_partial      # when their last words arrived: the caller's wait starts here
        self._stt_partial = None
        if self._held:                                  # the caller went on: one turn, not two
            text, language_code = f"{self._held[0]} {text}", language_code or self._held[1]
            self._held = None
            if self._hold_task and not self._hold_task.done():
                self._hold_task.cancel()
        wait = self._hold_for(text)
        if wait:
            self._held = (text, language_code)
            self.activity += 1
            self._hold_task = asyncio.create_task(self._release(wait))
            self._log("voice_metric", {"name": "turn_held", "value": round(wait, 2)})
            return
        self._answer(text, language_code)

    PCM_KEEP_BYTES = 8 * 16000 * 2             # the last 8 s of 16 kHz 16-bit caller audio

    def feed(self, pcm: bytes) -> None:
        """Keep the caller's recent audio for the optional turn model and for the recording of the call."""
        if self.tape:
            self.tape.hear(pcm)
        if self.turn_model is not None:
            self.pcm = (self.pcm + pcm)[-self.PCM_KEEP_BYTES:]

    def _hold_for(self, text: str) -> float:
        if not self.hold:
            return 0.0
        from haanji.voice.turns import HOLD_DIGITS_S, HOLD_S, is_unfinished
        digits = getattr(self.e, "awaiting", None) in ("auth", "otp")
        wait = HOLD_DIGITS_S if digits else HOLD_S
        if is_unfinished(text, awaiting_digits=digits):
            return wait
        if self.turn_model is not None and self.pcm:
            try:
                if self.turn_model.incomplete_prob(self.pcm, 16000) > 0.6:
                    return 1.0
            except Exception:                           # a broken model never holds a caller up
                return 0.0
        return 0.0

    async def _release(self, wait: float) -> None:
        await asyncio.sleep(wait)
        if self._held:
            text, lang = self._held
            self._held = None
            self._answer(text, lang)

    def _answer(self, text: str, language_code: str | None = None) -> None:
        self.activity += 1
        self._ignored = False
        self._no_resume()
        # The service's language label stays on the language of the sentence before, so the engine goes by the words.
        from haanji.lang.registry import other_language
        hint = other_language(language_code, text)
        if not self.e.wants_speech(text):
            # waiting for the keypad code, already reminded once: talk that is not about the code is most likely
            # someone else in the room. Stay quiet; the keypad, "send it again", "agent" and "cancel" still work.
            self._log("voice_metric", {"name": "speech_ignored_waiting_for_keypad", "value": 1})
            return
        sound = self.tape.cut() if self.tape else b""
        self._start(self._recorded(lambda: self.e.handle(text, lang_hint=hint), text, sound), heard=text)

    def _recorded(self, work: Callable[[], Any], text: str, sound: bytes) -> Callable[[], Any]:
        """The turn, and then its sound: only once the engine has read the words is it known whether they may be kept."""
        if not sound:
            return work

        def run():
            before, awaiting = self.tape.turns("caller"), self.e.awaiting
            reply = work()
            self.tape.heard(text, sound, "pcm", before, awaiting)
            return reply
        return run

    async def on_typed(self, text: str) -> None:
        """Words typed on the call page: the same turn as spoken ones, and what HaanJi was saying stops."""
        if self.speaking:
            await self.barge_in()
        self.activity += 1
        self._no_resume()
        self._start(lambda: self.e.handle(text), heard=text)

    def on_keypad(self, digits: str) -> None:
        """DTMF digits go to the gate only. They are never shown, spoken or logged."""
        self.activity += 1
        self._no_resume()
        self._start(lambda: self.e.keypad(digits), heard=None)

    async def greet(self, lang: str | None = None) -> None:
        r = self.e.greet(lang)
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
        tail = self._stt_tail_ms if heard is not None else None
        self._turn = asyncio.create_task(self._traced_run(work, heard, tail))

    async def _traced_run(self, work, heard, tail):
        with turn_trace.turn(tail):
            await self._run(work, heard)

    async def _run(self, work, heard: str | None) -> None:
        t0 = self.clock()
        if heard is not None:
            await self.send({"type": "heard", "text": heard})
        def guarded():
            if self.lock is None:
                return work()
            with self.lock:                    # one engine call at a time, whoever is asking (stream or REST)
                return work()
        job = asyncio.create_task(asyncio.to_thread(guarded))
        done, _ = await asyncio.wait({job}, timeout=self.filler_after)
        if not done:
            await self._filler()
        reply = await job
        self._open_with = reply if done and heard is not None else None
        await self._deliver(reply, t0)

    async def _filler(self) -> None:
        self._fillers += 1
        text = template(("filler", "filler_2", "filler_3")[(self._fillers - 1) % 3], self.e.lang)
        await self._say(text, self.e.lang, tag="filler")
        self._log("voice_metric", {"name": "filler_played", "value": 1})

    async def _opener(self, r) -> None:
        """ "Dekhiye." before an answer that was looked up, on every second such turn. Never before bad news,
        a question, an action or small talk. Its audio is kept, so the answer itself is made while it plays."""
        if r.move != "ANSWER" or not r.citations or r.end_call:
            return
        self._lookups += 1
        if self._lookups % 2 == 0:
            return
        await self._say(template(("opener", "opener_2", "opener_3")[self._lookups // 2 % 3], r.lang), r.lang, tag="filler")
        self._log("voice_metric", {"name": "opener_played", "value": 1})

    async def drain(self, timeout: float = 5.0) -> None:
        """Wait for a reply that is mid-send (for example the transfer line, which closes the call first)."""
        t0 = self.clock()
        while self._delivering and self.clock() - t0 < timeout:
            await asyncio.sleep(0.01)

    @property
    def busy(self) -> bool:
        return bool(self._turn and not self._turn.done())

    async def stt_failed(self, code) -> None:
        """Speech-to-text is gone for good: tell the caller and hand over to a person."""
        self._log("voice_error", {"component": "stt", "code": code})
        if self.on_stt_down is not None and not self.e.ended:
            await self.on_stt_down()
            return
        if not self.e.ended:
            await self._deliver(self.e.stt_unavailable(), self.clock(), measure=False)

    async def _deliver(self, r, t0: float, measure: bool = True) -> None:
        self._delivering += 1
        try:
            await self._deliver_inner(r, t0, measure)
        finally:
            self._delivering -= 1
            for who, n in self._said_by.items():
                self._log("voice_metric", {"name": "spoken_by", "voice": who, "value": n})
            self._said_by = {}

    async def _deliver_inner(self, r, t0: float, measure: bool) -> None:
        await self.send({"type": "reply", **asdict(r), "tier": int(self.e.s.tier), "awaiting": self.e.awaiting,
                         "ended": self.e.ended, "outcome": self.e.outcome, "source": "SIMULATED_CBS"})
        if self._open_with is r:
            await self._opener(r)              # before `_sending`: a caller who cuts in here must not leave it set
        self._sending = True
        self._reply_lang = r.lang
        first_ms = self._sound_at = None
        ready = self.clock()                   # the reply is decided and worded: from here on it is the voice's time
        parts = sentences(r.speak)
        self._parts_left = list(parts)
        try:
            for i, part in enumerate(parts):
                await self._say(part, r.lang, seq=i, track=True)
                self._parts_left = parts[i + 1:]
                if first_ms is None and measure:
                    heard, heard_mono = self._sound_at or (self.clock(), time.monotonic())   # the first piece, not the whole sentence
                    first_ms = (heard - t0) * 1000
                    since = {} if self._word_at is None else {
                        "since_last_word_ms": round((heard_mono - self._word_at) * 1000)}
                    self._word_at = None
                    timing = {"first_audio_ms": round(first_ms), **since, "think_ms": round((ready - t0) * 1000), "voice_ms": round((heard - ready) * 1000),
                              **({} if self._stt_tail_ms is None else {"listen_ms": round(self._stt_tail_ms)})}
                    self._log("latency", {"call_id": self.e.s.call_id, "streaming": True, **timing})
                    if self.show_timing:
                        await self.send({"type": "timing", **timing})
        finally:
            self._sending, self._parts_left = False, []
        if r.end_call:
            handoff = getattr(r, "handoff", None) or {}
            await self.send({"type": "ended", "outcome": self.e.outcome,
                             **({"summary": handoff["summary"]} if handoff.get("summary") else {})})

    async def _say(self, text: str, lang: str, seq: int = 0, tag: str = "reply", track: bool = False) -> None:
        started = time.perf_counter()
        if track and await self._say_in_pieces(text, lang, seq, tag):
            self._note_voice(text)
            turn_trace.record_ms("tts", (time.perf_counter() - started) * 1000)
            return
        try:
            pace = {"pace": p} if (p := self._pace(lang)) else {}
            audio = await asyncio.to_thread(lambda: self.tts.synthesize(text, lang, **self.tts_format, **pace))
        except SarvamError:
            await self.send({"type": "audio", "audio_b64": None, "text": text, "tag": tag, "seq": seq})
            return
        finally:
            turn_trace.record_ms("tts", (time.perf_counter() - started) * 1000)
        self._note_voice(text)
        mark = self._track(audio.audio_b64, audio.codec) if track and audio.audio_b64 else None
        if mark is not None:
            self._mark_text[mark] = text
        if track:
            self._spoken = (self._spoken + [text])[-4:]
        await self.send({"type": "audio", "audio_b64": audio.audio_b64, "codec": audio.codec, "tag": tag, "seq": seq,
                         "mark": mark})
        self._first_sound(track)
        if self.tape and tag == "reply" and audio.audio_b64:
            await asyncio.to_thread(self.tape.said, base64.b64decode(audio.audio_b64), audio.codec)

    def _note_voice(self, text: str) -> None:
        if who := getattr(self.tts, "name", ""):
            self._said_by[who] = self._said_by.get(who, 0) + len(text)

    def _first_sound(self, track: bool) -> None:
        if track and self._sound_at is None:
            self._sound_at = (self.clock(), time.monotonic())

    def _pace(self, lang: str) -> float | None:
        return pace_for(lang, getattr(self.e, "slow", False), getattr(self.e, "calm", False))

    async def _say_in_pieces(self, text: str, lang: str, seq: int, tag: str) -> bool:
        """On a phone line, or a page that can play pieces, send a sentence while it is still being made. False when nothing was sent: the caller of this
        then makes the whole sentence, with the spare voice if need be."""
        codec = self.piece_codec
        if codec is None or not hasattr(self.tts, "pieces"):
            return False
        pieces = self.tts.pieces(text, lang, self._pace(lang), **({} if codec == "mulaw" else {"codec": codec}))
        if pieces is None:
            return False
        done, broke, mark, sent, kept = object(), object(), None, False, bytearray()

        def following():
            try:
                return next(pieces, done)
            except SarvamError:
                return broke                   # half an amount must never stand: the whole sentence is said again
        self._spoken = (self._spoken + [text])[-4:]
        step, reply_n = None, self.tape.turns("agent") if self.tape and tag == "reply" else 0
        try:
            while True:
                step = asyncio.ensure_future(asyncio.to_thread(following))
                chunk = await asyncio.shield(step)
                if chunk is broke:
                    return False
                if chunk is done:
                    break
                kept += chunk
                audio = base64.b64encode(chunk).decode()
                last, mark = mark, self._track(audio, codec)
                if last is not None:
                    self._marks.pop(last, None)            # one open mark a sentence: its newest piece
                    self._mark_text.pop(last, None)
                self._mark_text[mark], sent = text, True
                await self.send({"type": "audio", "audio_b64": audio, "codec": codec, "tag": tag, "seq": seq, "mark": mark})
                self._first_sound(True)
        except asyncio.CancelledError:
            if reply_n and kept:                           # the caller cut in: keep what was said until then
                threading.Thread(target=self.tape.said, args=(*_to_keep(kept, codec), reply_n), daemon=True).start()
            raise
        finally:
            if step is not None and not step.done():       # the caller cut in: close the request once its read returns
                step.add_done_callback(lambda _: threading.Thread(target=pieces.close, daemon=True).start())
            else:
                await asyncio.to_thread(pieces.close)
        if reply_n and kept:
            await asyncio.to_thread(self.tape.said, *_to_keep(kept, codec), reply_n)
        return sent

    # ------------------------------------------------------------------ a false alarm: carry on
    def _no_resume(self) -> None:
        """The caller really said something (or pressed a key): what was cut stays cut."""
        self._cut = None
        if self._resume_task and not self._resume_task.done():
            self._resume_task.cancel()

    async def _resume_if_quiet(self) -> None:
        """HaanJi stopped for a sound that was not followed by words. Once the caller has been quiet for
        `resume_after` seconds, say the sentences that were cut again."""
        while time.monotonic() - self._last_partial < self.resume_after:
            await asyncio.sleep(min(0.05, self.resume_after / 4))
        if self._cut is None or self.e.ended:
            return
        texts, lang = self._cut
        self._cut = None
        self._log("voice_metric", {"name": "false_interruption", "value": 1})
        self._sending = True
        try:
            for part in texts:
                await self._say(part, lang, tag="again", track=True)
        finally:
            self._sending = False

    def _log(self, kind: str, data: dict) -> None:
        if self.ledger:
            self.ledger.append(kind, {"call_id": self.e.s.call_id, **data})


# ---------------------------------------------------------------------- keeping the ear open
FATAL_CLOSE = {1003, 4000}          # auth, quota, rate limit / bad parameters: retrying cannot help
BACKOFF_S = (0.5, 1.0, 2.0)         # waits before each reconnect; at most this many tries a minute
RETRY_WINDOW_S = 60.0
AUDIO_KEEP_S = 2.0                  # caller audio kept while reconnecting


class SttSupervisor:
    """Owns the speech-to-text socket for a call: reopens it when Sarvam closes it (60 s without
    speech, a 30-minute limit, a transient server error), keeps the last 2 s of caller audio while it
    does, and when the service is truly unavailable tells the caller and hands over to a person."""

    def __init__(self, make_stt: Callable[[], Any], session: StreamSession, *, sleep=asyncio.sleep,
                 clock: Callable[[], float] = time.monotonic, bytes_per_s: int = 32000):
        self.make, self.session, self.sleep, self.clock = make_stt, session, sleep, clock
        self._stt: Any = None
        self._buf: list[bytes] = []
        self._cap = int(bytes_per_s * AUDIO_KEEP_S)

    async def send_audio(self, pcm: bytes) -> None:
        """Never raises: audio that can't be sent now is kept (2 s) for after the reconnect."""
        if self._stt is not None:
            try:
                await self._stt.send_audio(pcm)
                return
            except Exception:  # noqa: BLE001 - closed socket
                pass
        self._buf.append(pcm)
        while len(self._buf) > 1 and sum(map(len, self._buf)) > self._cap:
            self._buf.pop(0)

    async def forget_language(self) -> None:
        """After every sentence. Left alone, the service hears the next one as the language of the last: "I lost my card" after
        Marathi became "Mi lost my card" (measured 27 December 2026). Quietly does nothing if there is no socket."""
        with contextlib.suppress(Exception):
            await self._stt.listen_for_any_language()

    async def _flush(self) -> None:
        pending, self._buf = self._buf, []
        for chunk in pending:
            await self._stt.send_audio(chunk)

    async def _once(self) -> int | None:
        """One connection's life. Returns the close code (None: unknown or never connected)."""
        try:
            async with self.make() as stt:
                self._stt = stt
                await self._flush()
                async for ev in stt.events():
                    if ev[0] == "partial":
                        await self.session.on_partial(ev[1])
                    elif ev[0] == "final":
                        self.session.on_final(ev[1], ev[2])
                        await self.forget_language()
                    elif ev[0] == "error":
                        self.session._log("voice_metric", {"name": "stt_error", "value": 1})
                    elif ev[0] == "closed":
                        return ev[1]
                return None
        except SarvamError:
            return None
        except Exception:  # noqa: BLE001 - a socket that dies mid-call is a close
            return None
        finally:
            self._stt = None

    async def run(self) -> str:
        """Listen until cancelled. Returns "unavailable" once the caller has been handed over."""
        tries: list[float] = []
        while True:
            code = await self._once()
            now = self.clock()
            tries = [t for t in tries if now - t < RETRY_WINDOW_S]
            if code in FATAL_CLOSE or len(tries) >= len(BACKOFF_S):
                await self.session.stt_failed(code)
                return "unavailable"
            await self.sleep(BACKOFF_S[len(tries)])
            tries.append(self.clock())
            self.session._log("voice_metric", {"name": "stt_reconnect", "value": code if code is not None else 0})


AWAY_ASKS = 2                       # "are you there?" this many times, then a polite close
AWAY_POLL_S = 0.5


async def watch_caller(session: StreamSession, after: float, *, sleep=asyncio.sleep) -> None:
    """Ask a silent caller if they are there, twice, then close with outcome caller_away.
    The clock only runs while nobody is speaking: not while HaanJi talks (or its audio plays), a turn is
    being worked on, or the caller is entering a code on the keypad."""
    quiet_since: float | None = None
    seen, asks = session.activity, 0
    while not session.e.ended:
        await sleep(AWAY_POLL_S)
        now = session.clock()
        if session.activity != seen:                       # the caller made a sound: start over
            seen, asks, quiet_since = session.activity, 0, None
        if session.speaking or session.busy or session.e.awaiting == "otp":
            quiet_since = None
            continue
        if quiet_since is None:
            quiet_since = now
        if now - quiet_since < after:
            continue
        quiet_since = None
        if asks < AWAY_ASKS:
            asks += 1
            await session._deliver(session.e.are_you_there(), now, measure=False)
        else:
            await session._deliver(session.e.caller_away(), now, measure=False)
            session._log("voice_metric", {"name": "caller_away", "value": 1})
