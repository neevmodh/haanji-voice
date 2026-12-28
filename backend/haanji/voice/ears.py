"""Which service hears the call. Sarvam first: 98 of 100 phone-quality lines understood, against 88 for OpenAI, and quicker. With
HAANJI_SPARE=openai, OpenAI takes over when Sarvam cannot be reached or refuses, in the middle of a call too."""
from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

from haanji.dialogue.services import spare_key
from haanji.voice import stream
from haanji.voice.openai_ear import OpenAiRealtimeStt
from haanji.voice.sarvam import SarvamError

REST_S = 300.0
_down_until = 0.0               # shared by every call on this server: a new caller does not wait for Sarvam to refuse again


class Ear:
    """Sarvam's ear with OpenAI behind it, one connection's life long."""

    def __init__(self, key: str, vad: dict, **sarvam):
        self.key, self.vad, self.sarvam, self.ear, self.spare = key, vad, sarvam, None, False

    async def __aenter__(self) -> "Ear":
        spare = spare_key()
        if self.key and not (spare and time.monotonic() < _down_until):
            try:
                self.ear = await stream.SarvamRealtimeStt(self.key, **self.sarvam, **self.vad).__aenter__()
                return self
            except SarvamError:
                if not spare:
                    raise
                _rest()
        if not spare:
            raise SarvamError("no speech-to-text service")
        self.ear, self.spare = await OpenAiRealtimeStt(spare, **self.vad).__aenter__(), True
        return self

    async def __aexit__(self, *exc) -> None:
        if self.ear:
            await self.ear.__aexit__(*exc)

    async def listen_for_any_language(self) -> None:
        await self.ear.listen_for_any_language()

    async def send_audio(self, pcm: bytes) -> None:
        await self.ear.send_audio(pcm)

    async def events(self) -> AsyncIterator[tuple[Any, ...]]:
        async for ev in self.ear.events():
            refused = ev[0] == "closed" and ev[1] in stream.FATAL_CLOSE or ev[0] == "error" and _no_credit(ev[1])
            if refused and not self.spare and spare_key():
                _rest()
                yield ("closed", None)              # the supervisor opens the next connection, which is the spare
                return
            yield ev


def _no_credit(message: str) -> bool:
    return any(w in str(message).lower() for w in ("credit", "quota", "insufficient"))


def _rest() -> None:
    global _down_until
    _down_until = time.monotonic() + REST_S
