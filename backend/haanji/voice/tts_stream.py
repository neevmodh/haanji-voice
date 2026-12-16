"""One Sarvam text-to-speech socket per call (issue #57).

The REST route pays a new connection, a queue wait and a full-sentence synthesis for every sentence. A socket kept open for the
whole call pays the connection once, and Sarvam sends audio in pieces as soon as each piece is ready. This class has the same
`synthesize(text, lang, **format)` call as `SarvamVoice`, so `StreamSession` does not change: it returns the sentence's audio
(the pieces joined) and records how long the first piece took. Any socket problem is answered by the ordinary REST call for
that sentence, so a call never breaks because of it.

On by default (HAANJI_TTS=ws); HAANJI_TTS=rest turns it off. Measured gain: docs/ops.md.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time

from haanji.voice.normalize import speakable
from haanji.lang.registry import sarvam_code
from haanji.voice.sarvam import SarvamError, SarvamVoice, TtsResult, voice_settings

TTS_WS_URL = "wss://api.sarvam.ai/text-to-speech/ws"
IDLE_CLOSE_S = 50.0           # Sarvam closes an idle socket after 60 s; ours is closed first and reopened on demand
RECV_TIMEOUT_S = 12.0


class StreamingTts:
    def __init__(self, voice: SarvamVoice, *, url: str | None = None, connect=None):
        self.voice = voice
        self.url = url or os.environ.get("SARVAM_TTS_WS_URL", TTS_WS_URL)
        self._connect = connect                     # tests give a connector that talks to a local fake server
        self._ws = None
        self._conf: tuple | None = None
        self._last_used = 0.0
        self._lock = threading.Lock()
        self.fallbacks = 0
        self.first_ms: list[float] = []             # time to the first audio piece, for the benchmark

    # the attributes the rest of the code reads from a voice
    def __getattr__(self, name):
        return getattr(self.voice, name)

    def close(self) -> None:
        with self._lock:
            self._drop()

    def _drop(self) -> None:
        ws, self._ws, self._conf = self._ws, None, None
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001 - closing a dead socket is not an error
                pass

    def _open(self):
        if self._connect:
            return self._connect(self.url)
        from websockets.sync.client import connect
        q = f"?model={self.voice.tts_model}&send_completion_event=true"
        return connect(self.url + q, additional_headers={"api-subscription-key": self.voice.key},
                       open_timeout=6, max_size=2**22)

    def synthesize(self, text: str, lang: str, pace: float | None = None, codec: str = "mp3", sample_rate: int = 22050) -> TtsResult:
        if not self.voice.enabled:
            raise SarvamError("SARVAM_API_KEY not set")
        try:
            return self._via_socket(text, lang, pace, codec, sample_rate)
        except Exception:  # noqa: BLE001 - any socket, protocol or timeout problem: the plain request answers instead
            self.fallbacks += 1
            with self._lock:
                self._drop()
            return self.voice.synthesize(text, lang, pace=pace, codec=codec, sample_rate=sample_rate)

    def _via_socket(self, text: str, lang: str, pace: float, codec: str, sample_rate: int) -> TtsResult:
        with self._lock:
            t0 = time.perf_counter()
            if self._ws is not None and time.monotonic() - self._last_used > IDLE_CLOSE_S:
                self._drop()
            if self._ws is None:
                self._ws = self._open()
            vs = voice_settings(lang)
            pace = pace if pace is not None else vs["pace"]
            conf = (sarvam_code(lang), self.voice.speaker_for(lang), pace, codec, sample_rate)
            if conf != self._conf:                  # the first message, and again whenever the language or format changes
                data = {"language_code": conf[0], "speaker": conf[1], "pace": pace, "speech_sample_rate": sample_rate,
                        "output_audio_codec": codec, "min_buffer_size": 30, "max_chunk_length": 150}
                if vs["pitch"]:
                    data["pitch"] = vs["pitch"]
                if self.voice.dict_id:
                    data["dict_id"] = self.voice.dict_id
                self._ws.send(json.dumps({"type": "config", "data": data}))
                self._conf = conf
            say = text if self.voice.dict_id else speakable(text)
            self._ws.send(json.dumps({"type": "text", "data": {"text": say}}))
            self._ws.send(json.dumps({"type": "flush"}))
            pieces: list[bytes] = []
            first = None
            while True:
                raw = self._ws.recv(timeout=RECV_TIMEOUT_S)
                msg = json.loads(raw)
                kind, data = msg.get("type"), msg.get("data") or {}
                if kind == "audio":
                    if first is None:
                        first = (time.perf_counter() - t0) * 1000
                    pieces.append(base64.b64decode(data.get("audio", "")))
                elif kind == "event" and data.get("event_type") == "final":
                    break
                elif kind == "error":
                    raise SarvamError(f"text-to-speech socket: {data.get('message', msg)}")
            if not pieces:
                raise SarvamError("text-to-speech socket returned no audio")
            self._last_used = time.monotonic()
            if first is not None:
                self.first_ms.append(first)
            audio = base64.b64encode(b"".join(pieces)).decode()
            return TtsResult(audio, codec, (time.perf_counter() - t0) * 1000)


def for_call(voice):
    """The voice a streaming call should use: the socket unless HAANJI_TTS=rest (or no key is set), else the plain voice."""
    if os.environ.get("HAANJI_TTS", "ws").lower() == "ws" and getattr(voice, "enabled", False):
        return StreamingTts(voice)
    return voice
