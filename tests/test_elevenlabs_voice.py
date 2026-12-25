"""ElevenLabs voice and the provider chain, with a fake HTTP server (no network, no key)."""
import base64
import json

import httpx
import pytest

from haanji.voice.elevenlabs import ElevenLabsVoice, VoiceChain, to_sarvam_code
from haanji.voice.sarvam import SarvamError, SttResult, TtsResult


def _eleven(handler):
    return ElevenLabsVoice(api_key="test", client=httpx.Client(base_url="https://x", transport=httpx.MockTransport(handler)))


def test_tts_returns_mp3_and_sends_text_and_model():
    seen = {}

    def h(req):
        seen.update(path=req.url.path, fmt=req.url.params["output_format"], body=json.loads(req.content))
        return httpx.Response(200, content=b"ID3fake")
    t = _eleven(h).synthesize("Aapka balance 500 rupaye hai", "hinglish")
    assert seen["path"].startswith("/v1/text-to-speech/") and seen["fmt"] == "mp3_44100_128"
    assert seen["body"]["model_id"] and "500" in seen["body"]["text"]
    assert t.codec == "mp3" and base64.b64decode(t.audio_b64) == b"ID3fake"


def test_tts_wav_wraps_pcm():
    t = _eleven(lambda req: httpx.Response(200, content=b"\x00\x00" * 160)).synthesize("hi", "en", codec="wav", sample_rate=16000)
    assert t.codec == "wav" and base64.b64decode(t.audio_b64)[:4] == b"RIFF"


def test_stt_maps_language_to_sarvam_code():
    r = _eleven(lambda req: httpx.Response(200, json={"text": " mera balance batao ", "language_code": "hin"})).transcribe(b"RIFF")
    assert r.transcript == "mera balance batao" and r.language_code == "hi-IN"
    assert to_sarvam_code("eng") == "en-IN" and to_sarvam_code("gu") == "gu-IN"


def test_errors_raise_sarvam_error():
    with pytest.raises(SarvamError, match="402"):
        _eleven(lambda req: httpx.Response(402, json={"detail": "quota"})).synthesize("hi", "en")


class _Fake:
    def __init__(self, fail=None):
        self.fail, self.calls, self.enabled = fail, 0, True

    def synthesize(self, *a, **kw):
        self.calls += 1
        if self.fail:
            raise SarvamError(self.fail)
        return TtsResult("QQ==", "mp3", 1.0)

    def transcribe(self, *a, **kw):
        return SttResult("ok", "en-IN", 1.0)


def test_chain_hands_over_when_the_first_has_no_credits_and_then_skips_it():
    broke, good = _Fake("text-to-speech 402: No credits available."), _Fake()
    chain = VoiceChain([broke, good])
    assert chain.synthesize("x", "en").audio_b64 == "QQ==" and good.calls == 1
    chain.synthesize("y", "en")
    assert broke.calls == 1 and good.calls == 2          # out of credits: not asked again on every turn


def test_chain_reports_every_failure():
    with pytest.raises(SarvamError, match="boom"):
        VoiceChain([_Fake("boom 500: down")]).synthesize("x", "en")


def test_chain_order_follows_haanji_voice(monkeypatch):
    from haanji.voice.elevenlabs import build_voice
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setenv("HAANJI_VOICE", "elevenlabs")
    assert build_voice().primary.__class__.__name__ == "ElevenLabsVoice"
    monkeypatch.setenv("HAANJI_VOICE", "")
    assert build_voice().primary.__class__.__name__ == "SarvamVoice"


def test_voice_status_names_provider_and_models():
    from fastapi.testclient import TestClient
    from haanji.api import app
    s = TestClient(app).get("/api/voice/status").json()
    assert {"server_voice", "provider", "streaming", "stt_model", "tts_model", "speaker"} <= set(s)


def test_tts_sends_the_reply_language():
    seen = {}

    def h(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, content=b"ID3")
    v = _eleven(h)
    v.synthesize("નમસ્તે", "gu")
    assert seen["language_code"] == "gu" and seen["model_id"] == "eleven_v4_turbo"
    v.synthesize("Namaste ji", "hinglish")
    assert seen["language_code"] == "hi"


def test_speaker_switch_changes_only_who_speaks(monkeypatch):
    from haanji.voice.elevenlabs import build_voice
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setenv("HAANJI_VOICE", "")
    monkeypatch.setenv("HAANJI_SPEAKER", "elevenlabs")
    chain = build_voice()
    assert chain.primary.__class__.__name__ == "SarvamVoice"          # still the one that listens
    assert chain.speaking.__class__.__name__ == "ElevenLabsVoice"


def test_speaker_without_credits_hands_over_and_listening_is_untouched():
    ear, mouth = _Fake(), _Fake("elevenlabs text-to-speech 402: no credits")
    chain = VoiceChain([ear, mouth], [mouth, ear])
    assert chain.synthesize("x", "en").audio_b64 == "QQ==" and (mouth.calls, ear.calls) == (1, 1)
    assert chain.speaking is ear and chain.transcribe(b"").transcript == "ok"


@pytest.mark.parametrize("setting, first, spare", [("elevenlabs", "ElevenLabsVoice", "SarvamVoice"),
                                                   ("", "SarvamVoice", "ElevenLabsVoice")])
def test_streaming_calls_follow_the_speaker_switch(monkeypatch, setting, first, spare):
    from haanji import api
    from haanji.voice.sarvam import SarvamVoice
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("HAANJI_SPEAKER", setting)
    v = api._with_spare(SarvamVoice(api_key="k"), "c1")
    assert v.first.voice.__class__.__name__ == first and v.spare.__class__.__name__ == spare
    v.close()


def test_cached_audio_of_two_elevenlabs_voices_is_kept_apart():
    from haanji.voice.tts_cache import CachedVoice
    a, b = ElevenLabsVoice(api_key="k"), ElevenLabsVoice(api_key="k")
    b.voice_id = "another"
    keys = {CachedVoice(v, frozenset({"hi"}))._key("hi", "en", {}) for v in (a, b)}
    assert len(keys) == 2


@pytest.mark.parametrize("written, spoken", [
    ("Your FD of ₹2,00,000 is safe.", "Your FD of 2 lakh rupees is safe."),
    ("You have ₹1,24,560.75.", "You have 1 lakh 24 thousand 560 rupees and 75 paise."),
    ("A loan of ₹1,05,00,000", "A loan of 1 crore 5 lakh rupees"),
    ("Your EMI is ₹9,164.", "Your EMI is ₹9,164."),
    ("₹99,999.50 left", "₹99,999.50 left"),
])
def test_english_amounts_are_said_the_indian_way(written, spoken):
    from haanji.voice.normalize import indian_english
    assert indian_english(written) == spoken


def test_only_english_amounts_are_rewritten_and_reference_hyphens_go():
    seen = {}

    def h(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, content=b"ID3")
    v = _eleven(h)
    v.synthesize("Reference HJ-48213, ₹2,00,000", "en")
    assert seen["text"] == "Reference HJ 48213, 2 lakh rupees"
    v.synthesize("₹2,00,000 hain", "hinglish")
    assert seen["text"] == "₹2,00,000 hain"
