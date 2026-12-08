"""Sarvam AI speech: Indian-language speech-to-text (Saaras) and text-to-speech (Bulbul).

Free signup credits cover hundreds of test minutes. Everything is configurable by
environment variable because model and voice names change between releases:

  SARVAM_API_KEY      required to enable server voice
  SARVAM_STT_MODEL    default saaras:v4
  SARVAM_STT_MODE     default translit  (Hindi words in Roman script, which the Hinglish
                      understanding layer reads best; 'codemix' keeps Devanagari)
  SARVAM_TTS_MODEL    default bulbul:v4-flash
  SARVAM_TTS_SPEAKER  default priya     (a generic voice; it does not imitate a real person)

If the key is missing or a call fails, the browser falls back to its built-in speech.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import httpx


BASE = "https://api.sarvam.ai"
from haanji.lang.registry import sarvam_code
KEYTERMS = ["AU Bank", "HaanJi", "FD", "EMI", "debit card", "credit card", "RuPay", "Royale", "Vikaas",
            "BSBDA", "Platinum", "OTP", "ATM", "POS", "online"]


@dataclass
class SttResult:
    transcript: str
    language_code: str | None
    ms: float


@dataclass
class TtsResult:
    audio_b64: str
    codec: str
    ms: float


class SarvamError(Exception):
    pass


class SarvamVoice:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.key = api_key if api_key is not None else os.environ.get("SARVAM_API_KEY", "")
        self.stt_model = os.environ.get("SARVAM_STT_MODEL", "saaras:v4")
        self.stt_mode = os.environ.get("SARVAM_STT_MODE", "translit")
        self.tts_model = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v4-flash")
        self.speaker = os.environ.get("SARVAM_TTS_SPEAKER", "priya")
        self._client = client or httpx.Client(base_url=BASE, timeout=httpx.Timeout(15.0, connect=5.0))

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def _headers(self) -> dict:
        return {"api-subscription-key": self.key}

    def transcribe(self, audio: bytes, filename: str = "turn.wav", content_type: str = "audio/wav",
                   mode: str | None = None, language_code: str = "unknown") -> SttResult:
        if not self.enabled:
            raise SarvamError("SARVAM_API_KEY not set")
        t0 = time.perf_counter()

        r = self._client.post("/speech-to-text", headers=self._headers(),
                              data={"model": self.stt_model, "mode": mode or self.stt_mode, "language_code": language_code,
                                    "keyterms": json.dumps(KEYTERMS)},
                              files={"file": (filename, audio, content_type)})
        if r.status_code != 200:
            raise SarvamError(f"speech-to-text {r.status_code}: {r.text[:200]}")
        body = r.json()
        return SttResult(body.get("transcript", ""), body.get("language_code"), (time.perf_counter() - t0) * 1000)

    def synthesize(self, text: str, lang: str, pace: float = 1.0) -> TtsResult:
        if not self.enabled:
            raise SarvamError("SARVAM_API_KEY not set")
        t0 = time.perf_counter()
        r = self._client.post("/text-to-speech", headers=self._headers(), json={
            "text": text, "language_code": sarvam_code(lang), "model": self.tts_model,
            "speaker": self.speaker, "pace": pace, "speech_sample_rate": 22050, "output_audio_codec": "mp3"})
        if r.status_code != 200:
            raise SarvamError(f"text-to-speech {r.status_code}: {r.text[:200]}")
        audios = r.json().get("audios") or []
        if not audios:
            raise SarvamError("text-to-speech returned no audio")
        return TtsResult(audios[0], "mp3", (time.perf_counter() - t0) * 1000)
