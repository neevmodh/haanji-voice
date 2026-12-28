"""Listening with OpenAI: the same shape as `SarvamRealtimeStt`, so either can hear a call (`voice/ears.py` picks).

`gpt-transcribe` hears one stretch of speech at a time: the service's own voice detection ends the turn, then the words
arrive in pieces. The four languages HaanJi speaks are given as hints. Audio goes in as 16-bit 16 kHz, and is sent at 24 kHz."""
from __future__ import annotations

import array
import base64
import json
import os
import re
from collections.abc import AsyncIterator
from typing import Any

from haanji.voice.sarvam import KEYTERMS, SarvamError

URL = "wss://api.openai.com/v1/realtime?intent=transcription"
LANGUAGES = ["en", "hi", "mr", "gu"]


def to_24k(pcm: bytes, last: int = 0) -> tuple[bytes, int]:
    """16 kHz to 24 kHz: three samples for every two, on a straight line between them. `last` joins one piece to the next."""
    x = array.array("h", pcm[:len(pcm) // 4 * 4])
    out = array.array("h", bytes(len(x) * 3))
    for i in range(0, len(x), 2):
        a, b, k = x[i], x[i + 1], i // 2 * 3
        out[k], out[k + 1], out[k + 2] = last, (last + 2 * a) // 3, (2 * a + b) // 3
        last = b
    return out.tobytes(), last


def clean(text: str) -> str:
    """The words without the Hindi full stop, which would stick to the last word ("चार आठ दो एक।" was read as 4, 8, 2)."""
    return " ".join(re.sub(r"[।॥|]", " ", text).split())


class OpenAiRealtimeStt:
    def __init__(self, api_key: str, *, silence_ms: int = 500, min_speech_ms: int | None = None, threshold: float | None = None):
        self.key, self.silence_ms, self.threshold = api_key, silence_ms, threshold or 0.5
        self._ws: Any = None
        self._last, self._pieces = 0, {}

    def _session(self) -> dict:
        return {"type": "session.update", "session": {"type": "transcription", "audio": {"input": {
            "format": {"type": "audio/pcm", "rate": 24000},
            "transcription": {"model": os.environ.get("OPENAI_STT_MODEL", "gpt-transcribe"), "languages": LANGUAGES, "keywords": [*KEYTERMS, "gold loan", "zero balance", "kist"],
                              "prompt": "A customer in India speaking to a bank's phone assistant about accounts, cards, loans and deposits."},
            "turn_detection": {"type": "server_vad", "silence_duration_ms": self.silence_ms, "threshold": self.threshold, "prefix_padding_ms": 300}}}}}

    async def __aenter__(self) -> "OpenAiRealtimeStt":
        from websockets.asyncio.client import connect
        try:
            self._ws = await connect(URL, additional_headers={"Authorization": f"Bearer {self.key}"}, open_timeout=8, max_size=2**20)
            await self._ws.send(json.dumps(self._session()))
        except Exception as err:  # noqa: BLE001 - network and auth errors alike
            raise SarvamError(f"OpenAI speech-to-text connect failed: {type(err).__name__}") from err
        return self

    async def __aexit__(self, *exc) -> None:
        if self._ws:
            await self._ws.close()

    async def listen_for_any_language(self) -> None:
        """Every turn is heard afresh: nothing to reset."""

    async def send_audio(self, pcm: bytes) -> None:
        up, self._last = to_24k(pcm, self._last)
        await self._ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(up).decode()}))

    async def events(self) -> AsyncIterator[tuple]:
        try:
            async for raw in self._ws:
                if ev := self._parse(raw):
                    yield ev
        except Exception as err:  # noqa: BLE001 - a dropped connection is a close, not a crash
            yield ("closed", getattr(getattr(err, "rcvd", None), "code", None))
            return
        yield ("closed", getattr(self._ws, "close_code", None))

    def _parse(self, raw) -> tuple | None:
        ev = json.loads(raw)
        kind = ev.get("type", "")
        if kind == "conversation.item.input_audio_transcription.delta":
            item = ev.get("item_id")
            self._pieces[item] = self._pieces.get(item, "") + (ev.get("delta") or "")
            return ("partial", self._pieces[item])
        if kind == "conversation.item.input_audio_transcription.completed":
            self._pieces.pop(ev.get("item_id"), None)
            words, heard = clean(ev.get("transcript") or ""), ev.get("languages") or []
            code = (heard[0].get("code") if isinstance(heard[0], dict) else heard[0]) if heard else None
            if code == "en" and not re.search(r"[a-zA-Z]", words):
                code = None                          # it calls Hindi "English" when the caller mixes the two
            return ("final", words, f"{code}-IN" if code in LANGUAGES else None)
        if kind == "error" or kind.endswith("transcription.failed"):
            return ("error", str((ev.get("error") or {}).get("message", "error"))[:200])
        return None
