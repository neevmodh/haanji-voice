"""Sarvam AI speech: Indian-language speech-to-text (Saaras) and text-to-speech (Bulbul).

Free signup credits cover hundreds of test minutes. Everything is configurable by
environment variable because model and voice names change between releases:

  SARVAM_API_KEY      required to enable server voice
  SARVAM_STT_MODEL    default saaras:v4
  SARVAM_STT_MODE     default translit  (Hindi words in Roman script, which the Hinglish
                      understanding layer reads best; 'codemix' keeps Devanagari)
  SARVAM_TTS_MODEL    default bulbul:v4-flash
  SARVAM_TTS_SPEAKER  optional: one speaker for every language (default: per-language map below)

If the key is missing or a call fails, the browser falls back to its built-in speech.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx


BASE = "https://api.sarvam.ai"
from haanji.lang.registry import sarvam_code
from haanji.voice.normalize import speakable

DICT_MODELS = {"bulbul:v3", "bulbul:v4-flash"}    # the models Sarvam supports pronunciation dictionaries on
# Bulbul v4 voices are per language and style. One female voice family where it exists, so
# HaanJi sounds like the same assistant when the caller switches language. Stock voices only.
def _load_voices() -> tuple[dict, dict]:
    """Speaker, pace and pitch per language, from data/lang/voices.yaml (data, not code)."""
    import yaml
    path = Path(__file__).resolve().parents[3] / "data" / "lang" / "voices.yaml"
    cfg = yaml.safe_load(path.read_text())
    base = cfg.get("default", {})
    return cfg["languages"], base


VOICES, VOICE_DEFAULT = _load_voices()
SPEAKERS = {lang: v["speaker"] for lang, v in VOICES.items()}


def voice_settings(lang: str) -> dict:
    """pace and pitch for a language (its own value, else the default)."""
    v = VOICES.get(lang, VOICES["hi"])
    return {"pace": v.get("pace", VOICE_DEFAULT.get("pace", 1.0)), "pitch": v.get("pitch", VOICE_DEFAULT.get("pitch", 0.0))}


def slow_pace(lang: str) -> float:
    """The pace after "dheere boliye": a fifth slower than the language's usual pace."""
    return round(voice_settings(lang)["pace"] * 0.8, 2)


KEYTERMS = ["AU Bank", "HaanJi", "FD", "EMI", "debit card", "credit card", "RuPay", "Royale", "Vikaas",
            "BSBDA", "Platinum", "OTP", "ATM", "POS", "online",
            # misheard on a real phone call, 26 Dec 2026 ("dusre khaate mein" came back as "dusri baat")
            "balance", "transaction", "kharcha", "khaata", "pehla wala", "doosra wala", "dusre khaate mein"]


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
        self.speaker_override = os.environ.get("SARVAM_TTS_SPEAKER", "")
        # a pronunciation dictionary (made with `haanji voice-dict`); only some models support one
        self.dict_id = (os.environ.get("SARVAM_TTS_DICT_ID", "").strip()
                        if self.tts_model in DICT_MODELS else "")
        self._client = client or httpx.Client(base_url=BASE, timeout=httpx.Timeout(15.0, connect=5.0))

    def speaker_for(self, lang: str) -> str:
        if VOICES.get(lang, {}).get("model"):          # a per-language model has its own speaker names
            return SPEAKERS[lang]
        return self.speaker_override or SPEAKERS.get(lang, SPEAKERS["hi"])

    @property
    def speaker(self) -> str:
        return self.speaker_override or "per-language (ishita / pooja)"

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

    def create_pronunciation_dictionary(self, path) -> str:
        """Upload a pronunciation JSON file; returns the dictionary_id to set as SARVAM_TTS_DICT_ID."""
        if not self.enabled:
            raise SarvamError("SARVAM_API_KEY not set")
        p = Path(path)
        r = self._client.post("/text-to-speech/pronunciation-dictionary", headers=self._headers(),
                              files={"file": (p.name, p.read_bytes(), "application/json")})
        if r.status_code != 200:
            raise SarvamError(f"pronunciation dictionary {r.status_code}: {r.text[:200]}")
        return r.json()["dictionary_id"]

    def synthesize(self, text: str, lang: str, pace: float | None = None, codec: str = "mp3",
                   sample_rate: int = 22050) -> TtsResult:
        if not self.enabled:
            raise SarvamError("SARVAM_API_KEY not set")
        t0 = time.perf_counter()
        vs = voice_settings(lang)
        model = VOICES.get(lang, {}).get("model") or self.tts_model   # Malayalam, Odia: only bulbul:v3 has voices
        dict_id = self.dict_id if model == self.tts_model else ""     # a dictionary belongs to one model
        body = {"text": text if dict_id else speakable(text),   # no dictionary: spell the acronyms out ourselves
                "language_code": sarvam_code(lang), "model": model,
                "speaker": self.speaker_for(lang), "pace": pace if pace is not None else vs["pace"],
                "speech_sample_rate": sample_rate, "output_audio_codec": codec}
        if vs["pitch"]:
            body["pitch"] = vs["pitch"]
        if dict_id:
            body["dict_id"] = dict_id
        r = self._client.post("/text-to-speech", headers=self._headers(), json=body)
        if r.status_code != 200:
            raise SarvamError(f"text-to-speech {r.status_code}: {r.text[:200]}")
        audios = r.json().get("audios") or []
        if not audios:
            raise SarvamError("text-to-speech returned no audio")
        return TtsResult(audios[0], codec, (time.perf_counter() - t0) * 1000)


def hear(voice: SarvamVoice, audio: bytes, filename: str, content_type: str,
         known_lang: str | None) -> tuple[SttResult, str | None, str | None]:
    """Transcribe one caller turn the right way for their language.

    Returns (result, caller_lang, lang_hint). The first time a regional language is heard, the
    same audio is heard again in the mode that language needs (native script for Marathi and
    Gujarati, translation to English for the rest). `lang_hint` is set when the transcript is
    a translation, so replies and logs still use the caller's own language.
    """
    from haanji.lang.registry import NATIVE_UNDERSTANDING, from_sarvam, stt_plan, trusted_guess
    if known_lang in ("en", "hi", "hinglish"):
        known_lang = None                          # these three are heard the same way, and the caller may still change
    mode, code = stt_plan(known_lang)
    stt = voice.transcribe(audio, filename, content_type, mode=mode, language_code=code)
    guess = from_sarvam(stt.language_code)
    lang = known_lang or (guess if guess in ("en", "hi") else trusted_guess(guess, stt.transcript))
    if lang and lang not in ("en", "hi") and known_lang is None:
        mode, code = stt_plan(lang)
        again = voice.transcribe(audio, filename, content_type, mode=mode, language_code=code)
        again.ms += stt.ms
        stt = again
    hint = lang if lang and lang not in NATIVE_UNDERSTANDING else None
    return stt, lang, hint
