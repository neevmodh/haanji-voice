"""ElevenLabs speech-to-text (Scribe) and text-to-speech, with the same calls as `SarvamVoice`.

`VoiceChain` tries each voice in order: with HAANJI_VOICE=elevenlabs ElevenLabs answers first,
otherwise Sarvam does and ElevenLabs takes over when Sarvam fails (for example when its credits run
out). HAANJI_SPEAKER=elevenlabs changes only who speaks, on every kind of call: Sarvam still listens,
and speaks whenever ElevenLabs cannot. Keys come only from the environment: ELEVENLABS_API_KEY, and optionally ELEVENLABS_VOICE_ID,
ELEVENLABS_TTS_MODEL and ELEVENLABS_STT_MODEL.
"""
from __future__ import annotations

import base64
import io
import os
import threading
import time
import wave
from functools import lru_cache

import httpx

from haanji.voice.chunking import sentences
from haanji.voice.normalize import indian_english, plain_references, speakable
from haanji.voice.sarvam import SarvamError, SttResult, TtsResult

BASE = "https://api.elevenlabs.io"
DEFAULT_VOICE = "OtEfb2LVzIE45wdYe54M"   # "Zara", an Indian customer-service voice from the ElevenLabs library
SPEAK_TIMEOUT_S = 8.0                    # a caller is waiting: a slow answer goes to the other voice instead

# ElevenLabs reports ISO-639-3 codes; the rest of HaanJi speaks Sarvam's BCP-47 codes.
_ISO3_TO_SARVAM = {"eng": "en-IN", "hin": "hi-IN", "mar": "mr-IN", "guj": "gu-IN", "ben": "bn-IN", "tam": "ta-IN",
                   "tel": "te-IN", "kan": "kn-IN", "mal": "ml-IN", "pan": "pa-IN", "ori": "od-IN", "urd": "ur-IN"}
_ISO1_TO_SARVAM = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN", "gu": "gu-IN", "bn": "bn-IN", "ta": "ta-IN",
                   "te": "te-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "or": "od-IN", "ur": "ur-IN"}


def to_sarvam_code(code: str | None) -> str | None:
    c = (code or "").lower()
    return _ISO3_TO_SARVAM.get(c) or _ISO1_TO_SARVAM.get(c[:2])


def tts_language(lang: str | None) -> str | None:
    """HaanJi's language code as ElevenLabs' ISO 639-1 code (Hinglish is spoken as Hindi)."""
    if not lang:
        return None
    if lang == "hinglish":
        return "hi"
    return lang.split("-")[0].lower()[:2] or None


def _wav(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


# The plan allows two requests at once; the others get "429 concurrent_limit_exceeded". One sentence takes about 0.4 s,
# so waiting a moment is far better for a caller than hearing the browser's voice.
_SLOTS = threading.BoundedSemaphore(max(1, int(os.environ.get("ELEVENLABS_CONCURRENCY", "2"))))
RETRY_AFTER_S = (0.25, 0.5, 0.8)        # another server may hold the slots, so a refused request is tried again


@lru_cache(maxsize=1)
def _brisk() -> frozenset[str]:
    """The lines that only open a call or an answer. Said at an easy pace, they keep the caller waiting. The sentence with
    HaanJi's name is left out: said fast, the name is lost."""
    from haanji.dialogue.templates import T
    lines = [t for k in ("greeting", "opener", "opener_2", "opener_3") for t in T[k].values()]
    return frozenset(s for t in lines for s in sentences(t) if "HaanJi" not in s)


class ElevenLabsVoice:
    name = "elevenlabs"

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.key = api_key if api_key is not None else os.environ.get("ELEVENLABS_API_KEY", "")
        self.voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or DEFAULT_VOICE
        # v4 turbo speaks every Indian language HaanJi answers in (Gujarati and Marathi too), at half the credits
        self.tts_model = os.environ.get("ELEVENLABS_TTS_MODEL", "eleven_v4_turbo")
        self.stt_model = os.environ.get("ELEVENLABS_STT_MODEL", "scribe_v2")
        self._client = client or httpx.Client(base_url=BASE, timeout=httpx.Timeout(20.0, connect=5.0))

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    @property
    def speaker(self) -> str:
        return self.voice_id

    def speaker_for(self, lang: str) -> str:
        return self.voice_id            # one voice for every language; the audio cache tells voices apart by this

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict:
        return {"xi-api-key": self.key}

    delivery = "tags-1"                 # part of the audio cache's key for slow sentences: raise it when `_script` changes

    def _script(self, text: str, lang: str, pace: float | None) -> str:
        """What is sent to the voice. The v4 models ignore `speed`; they take their pace from a tag, which is not read aloud."""
        say = plain_references(speakable(text))
        if lang.split("-")[0].lower() == "en":
            say = indian_english(say)
        if self.tts_model.startswith("eleven_v4"):
            if pace is not None and pace < 1:
                return f"[slowly] {say}"
            if text in _brisk():
                return f"[speaking quickly] {say}"
        return say

    def _post(self, path: str, **kw) -> httpx.Response:
        for wait in (*RETRY_AFTER_S, None):
            with _SLOTS:
                try:
                    r = self._client.post(path, headers=self._headers(), **kw)
                except httpx.HTTPError as err:
                    raise SarvamError(f"elevenlabs: {type(err).__name__}") from err
            if r.status_code != 429 or wait is None:
                return r
            time.sleep(wait)

    def transcribe(self, audio: bytes, filename: str = "turn.wav", content_type: str = "audio/wav",
                   mode: str | None = None, language_code: str = "unknown") -> SttResult:
        if not self.enabled:
            raise SarvamError("ELEVENLABS_API_KEY not set")
        t0 = time.perf_counter()
        data = {"model_id": self.stt_model, "tag_audio_events": "false"}
        if language_code and language_code != "unknown":
            data["language_code"] = language_code.split("-")[0]
        r = self._post("/v1/speech-to-text", data=data, files={"file": (filename, audio, content_type)})
        if r.status_code != 200:
            raise SarvamError(f"elevenlabs speech-to-text {r.status_code}: {r.text[:200]}")
        body = r.json()
        return SttResult(body.get("text", "").strip(), to_sarvam_code(body.get("language_code")),
                         (time.perf_counter() - t0) * 1000)

    def synthesize(self, text: str, lang: str, pace: float | None = None, codec: str = "mp3",
                   sample_rate: int = 22050) -> TtsResult:
        if not self.enabled:
            raise SarvamError("ELEVENLABS_API_KEY not set")
        t0 = time.perf_counter()
        rate = sample_rate if sample_rate in (16000, 22050, 24000, 44100) else 16000
        fmt = {"mp3": "mp3_44100_128", "mulaw": "ulaw_8000", "opus": "opus_48000_32"}.get(codec, f"pcm_{rate}")   # mulaw: a phone line
        say = self._script(text, lang, pace)
        body = {"text": say, "model_id": self.tts_model,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "speed": pace or 1.0}}
        code = tts_language(lang)
        if code and self.tts_model not in ("eleven_multilingual_v2",):   # v2 picks the language itself
            body["language_code"] = code
        r = self._post(f"/v1/text-to-speech/{self.voice_id}", params={"output_format": fmt}, json=body,
                       timeout=httpx.Timeout(SPEAK_TIMEOUT_S, connect=3.0))
        if r.status_code != 200:
            raise SarvamError(f"elevenlabs text-to-speech {r.status_code}: {r.text[:200]}")
        audio = r.content if codec in ("mp3", "mulaw", "opus") else _wav(r.content, rate)
        return TtsResult(base64.b64encode(audio).decode(), codec if codec in ("mp3", "mulaw", "opus") else "wav",
                         (time.perf_counter() - t0) * 1000)

    def stream(self, text: str, lang: str, pace: float | None = None, codec: str = "mulaw"):
        """The same sentence in pieces as they are made, for a phone line (mu-law, 8 kHz) or the call page ("pcm24": 16-bit,
        24 kHz): the caller hears the first words while the rest is still being spoken by the model. Raises before the
        first piece, or not at all worth retrying."""
        fmt, piece = ("pcm_24000", 9600) if codec == "pcm24" else ("ulaw_8000", 1600)      # 0.2 s of sound a piece
        say = self._script(text, lang, pace)
        body = {"text": say, "model_id": self.tts_model,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "speed": pace or 1.0}}
        code = tts_language(lang)
        if code and self.tts_model not in ("eleven_multilingual_v2",):
            body["language_code"] = code
        try:
            with _SLOTS, self._client.stream("POST", f"/v1/text-to-speech/{self.voice_id}/stream", headers=self._headers(),
                                             params={"output_format": fmt}, json=body,
                                             timeout=httpx.Timeout(SPEAK_TIMEOUT_S, connect=3.0)) as r:
                if r.status_code != 200:
                    raise SarvamError(f"elevenlabs text-to-speech {r.status_code}")
                yield from r.iter_bytes(piece)
        except httpx.HTTPError as err:
            raise SarvamError(f"elevenlabs: {type(err).__name__}") from err


class SpareVoice:
    """Speech for one streaming call: the call's own voice, and a second provider for any sentence it cannot say.
    After two failures in a row the first voice is not tried again on this call, so the caller does not wait for it."""

    def __init__(self, first, spare, on_switch=None):
        self.first, self.spare, self.failures, self._on_switch = first, spare, 0, on_switch
        self.name = getattr(first, "name", "")         # whose voice said the last sentence

    def pieces(self, text: str, lang: str, pace: float | None = None, codec: str = "mulaw"):
        """Audio in pieces when the first voice can do that and has no kept copy of the sentence; None otherwise."""
        fixed = getattr(self.first, "fixed", ())
        voice = getattr(self.first, "voice", self.first)
        if self.failures >= 2 or text in fixed or not isinstance(voice, ElevenLabsVoice):
            return None
        self.name = voice.name
        return voice.stream(text, lang, pace, codec)

    def synthesize(self, *a, **kw) -> TtsResult:
        if self.failures < 2:
            try:
                r = self.first.synthesize(*a, **kw)
                self.failures = 0
                self.name = getattr(self.first, "name", "")
                return r
            except (SarvamError, httpx.HTTPError):
                self.failures += 1
                if self.failures == 1 and self._on_switch:
                    self._on_switch()
        self.name = getattr(self.spare, "name", "")
        try:
            return self.spare.synthesize(*a, **kw)
        except httpx.HTTPError as err:
            raise SarvamError(f"spare voice: {type(err).__name__}") from err

    def close(self) -> None:
        for v in (self.first, self.spare):
            if hasattr(v, "close"):
                v.close()


class VoiceChain:
    """The first voice that works answers; a failing provider (no credits, outage) hands over to the next."""

    COOLDOWN_S = 600   # a provider out of credits (402) or refusing the key (401) is skipped for a while

    def __init__(self, voices: list, speakers: list | None = None):
        self.voices = voices
        self.speakers = speakers or voices          # the same voices, in the order they are asked to speak
        self._down: dict[int, float] = {}

    @property
    def _live(self) -> list:
        return self._up(self.voices)

    def _up(self, voices: list) -> list:
        now = time.monotonic()
        live = [v for v in voices if v.enabled]
        up = [v for v in live if self._down.get(id(v), 0) <= now]
        return up or live          # all down: try them anyway rather than go silent

    @property
    def enabled(self) -> bool:
        return bool(self._live)

    @property
    def primary(self):
        return (self._live or self.voices)[0]

    @property
    def speaking(self):
        return (self._up(self.speakers) or self.speakers)[0]

    def __getattr__(self, name):            # stt_model, tts_model, speaker... of the voice that answers first
        return getattr(self.primary, name)

    def _each(self, call, voices: list | None = None):
        errors = []
        for v in self._up(voices or self.voices):
            try:
                return call(v)
            except (SarvamError, httpx.HTTPError) as err:
                errors.append(str(err))
                if any(f" {code}:" in str(err) for code in (401, 402, 403)):
                    self._down[id(v)] = time.monotonic() + self.COOLDOWN_S
        raise SarvamError("; ".join(errors) or "no voice provider configured")

    def transcribe(self, *a, **kw) -> SttResult:
        return self._each(lambda v: v.transcribe(*a, **kw))

    def synthesize(self, *a, first: str = "", **kw) -> TtsResult:
        """`first` names the voice to ask before the others; the rest still stand in when it fails."""
        def say(v):
            r = v.synthesize(*a, **kw)
            r.voice = getattr(v, "name", "")
            return r
        return self._each(say, sorted(self.speakers, key=lambda v: getattr(v, "name", "") != first) if first else self.speakers)


def speaks_first() -> bool:
    """True when ElevenLabs is HaanJi's speaking voice (Sarvam keeps listening either way)."""
    return os.environ.get("HAANJI_SPEAKER", "").strip().lower() == "elevenlabs"


def build_voice():
    from haanji.voice.sarvam import SarvamVoice
    sarvam, eleven = SarvamVoice(), ElevenLabsVoice()
    order = [eleven, sarvam] if os.environ.get("HAANJI_VOICE", "").lower() == "elevenlabs" else [sarvam, eleven]
    return VoiceChain(order, [eleven, sarvam] if speaks_first() else None)
