import base64
import json

import httpx

from haanji.voice.sarvam import SarvamVoice


def fake_client(log):
    def handler(request: httpx.Request) -> httpx.Response:
        log.append(request)
        if request.url.path == "/speech-to-text":
            return httpx.Response(200, json={"request_id": "r1", "transcript": "mera balance kitna hai",
                                             "language_code": "hi-IN"})
        if request.url.path == "/text-to-speech":
            return httpx.Response(200, json={"request_id": "r2", "audios": [base64.b64encode(b"ID3").decode()]})
        return httpx.Response(404)
    return httpx.Client(base_url="https://api.sarvam.ai", transport=httpx.MockTransport(handler))


def test_disabled_without_key():
    assert not SarvamVoice(api_key="").enabled


def test_transcribe_and_synthesize_request_shape():
    log = []
    v = SarvamVoice(api_key="test-key", client=fake_client(log))
    stt = v.transcribe(b"RIFF....", "turn.wav")
    assert stt.transcript == "mera balance kitna hai" and stt.language_code == "hi-IN"
    req = log[0]
    assert req.headers["api-subscription-key"] == "test-key"
    assert b'name="model"' in req.content and b"saaras" in req.content
    tts = v.synthesize("Ho gaya.", "hinglish")
    body = json.loads(log[1].content)
    assert body["language_code"] == "hi-IN" and body["speaker"] and tts.audio_b64


def test_errors_are_raised_not_swallowed():
    import pytest

    from haanji.voice.sarvam import SarvamError
    c = httpx.Client(base_url="https://api.sarvam.ai",
                     transport=httpx.MockTransport(lambda r: httpx.Response(429, text="rate limited")))
    with pytest.raises(SarvamError):
        SarvamVoice(api_key="k", client=c).synthesize("hi", "en")
