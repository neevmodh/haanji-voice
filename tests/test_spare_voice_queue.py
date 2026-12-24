"""ElevenLabs refuses a third request at the same time ("429 concurrent_limit_exceeded", seen on 25 December)."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from haanji.voice import elevenlabs
from haanji.voice.elevenlabs import ElevenLabsVoice
from haanji.voice.sarvam import SarvamError


def voice(handler):
    return ElevenLabsVoice("key", client=httpx.Client(base_url="https://x", transport=httpx.MockTransport(handler)))


def test_eight_sentences_at_once_never_break_the_limit_and_all_are_spoken():
    now, most, lock = 0, 0, threading.Lock()

    def provider(request):
        nonlocal now, most
        with lock:
            now += 1
            most = max(most, now)
        time.sleep(0.02)
        with lock:
            now -= 1
        return httpx.Response(200, content=b"sound")
    v = voice(provider)
    with ThreadPoolExecutor(8) as pool:
        assert len([r for r in pool.map(lambda i: v.synthesize(f"line {i}", "en"), range(8)) if r.audio_b64]) == 8
    assert most == 2


def test_a_refused_request_is_tried_again_and_a_lasting_refusal_is_an_error(monkeypatch):
    monkeypatch.setattr(elevenlabs, "RETRY_AFTER_S", (0, 0, 0))
    answers = [429, 429, 200]
    assert voice(lambda r: httpx.Response(answers.pop(0), content=b"sound")).synthesize("hello", "en").audio_b64
    asked = []
    with pytest.raises(SarvamError, match="429"):
        voice(lambda r: asked.append(1) or httpx.Response(429, text="busy")).synthesize("hello", "en")
    assert len(asked) == 4


def test_a_lost_connection_is_a_voice_error_not_a_crash():
    def gone(request):
        raise httpx.ConnectError("no network")
    with pytest.raises(SarvamError, match="ConnectError"):
        voice(gone).synthesize("hello", "en")
