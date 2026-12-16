"""The text-to-speech socket (#57): config order, flush, language change, fallback. A local fake server, no network."""
import base64
import json
import threading

import pytest
from websockets.sync.server import serve

from haanji.voice.sarvam import SarvamVoice, TtsResult
from haanji.voice.tts_stream import StreamingTts, for_call


class Fake:
    """A Sarvam-like text-to-speech server: answers each flush with two audio pieces and a final event."""

    def __init__(self, fail_after=None, error=False):
        self.seen, self.fail_after, self.error, self.connections = [], fail_after, error, 0
        self.server = serve(self._handle, "127.0.0.1", 0)
        self.url = f"ws://127.0.0.1:{self.server.socket.getsockname()[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _handle(self, ws):
        self.connections += 1
        for raw in ws:
            msg = json.loads(raw)
            self.seen.append(msg)
            if msg["type"] == "flush":
                if self.error:
                    ws.send(json.dumps({"type": "error", "data": {"message": "boom"}}))
                    continue
                if self.fail_after is not None and self.seen.count(msg) > self.fail_after:
                    ws.close()
                    return
                for piece in (b"AAAA", b"BBBB"):
                    ws.send(json.dumps({"type": "audio", "data": {"audio": base64.b64encode(piece).decode()}}))
                ws.send(json.dumps({"type": "event", "data": {"event_type": "final"}}))

    def stop(self):
        self.server.shutdown()


class PlainVoice(SarvamVoice):
    def __init__(self):
        super().__init__(api_key="test-key")
        self.rest_calls = []

    def synthesize(self, text, lang, pace=1.0, codec="mp3", sample_rate=22050):
        self.rest_calls.append(text)
        return TtsResult(base64.b64encode(b"REST").decode(), codec, 1.0)


@pytest.fixture
def fake():
    f = Fake()
    yield f
    f.stop()


def make(fake):
    from websockets.sync.client import connect
    voice = PlainVoice()
    return voice, StreamingTts(voice, url=fake.url, connect=lambda url: connect(url))


def test_config_comes_first_then_text_then_flush_and_the_pieces_are_joined(fake):
    voice, tts = make(fake)
    r = tts.synthesize("Hello there", "en")
    assert [m["type"] for m in fake.seen] == ["config", "text", "flush"]
    assert fake.seen[0]["data"]["language_code"] == "en-IN"
    assert base64.b64decode(r.audio_b64) == b"AAAABBBB" and r.codec == "mp3"
    assert voice.rest_calls == [] and len(tts.first_ms) == 1
    tts.close()


def test_the_socket_is_reused_and_config_is_sent_again_only_when_the_language_changes(fake):
    _, tts = make(fake)
    tts.synthesize("One", "en")
    tts.synthesize("Two", "en")
    tts.synthesize("तीन", "hi")
    assert fake.connections == 1
    assert [m["type"] for m in fake.seen].count("config") == 2
    assert fake.seen[-3]["data"]["language_code"] == "hi-IN"
    tts.close()


def test_phone_format_is_asked_for_on_the_socket(fake):
    _, tts = make(fake)
    tts.synthesize("Hello", "en", codec="mulaw", sample_rate=8000)
    d = fake.seen[0]["data"]
    assert d["output_audio_codec"] == "mulaw" and d["speech_sample_rate"] == 8000
    tts.close()


def test_a_socket_error_answers_with_the_plain_request_and_the_call_goes_on():
    f = Fake(error=True)
    try:
        voice, tts = make(f)
        r = tts.synthesize("Hello", "en")
        assert base64.b64decode(r.audio_b64) == b"REST" and tts.fallbacks == 1 and voice.rest_calls == ["Hello"]
    finally:
        f.stop()


def test_a_socket_that_cannot_connect_falls_back_too():
    voice = PlainVoice()
    tts = StreamingTts(voice, url="ws://127.0.0.1:1", connect=lambda url: (_ for _ in ()).throw(OSError("refused")))
    assert base64.b64decode(tts.synthesize("Hello", "en").audio_b64) == b"REST" and tts.fallbacks == 1


def test_a_dropped_socket_reconnects_on_the_next_sentence():
    f = Fake(fail_after=1)
    try:
        voice, tts = make(f)
        assert base64.b64decode(tts.synthesize("One", "en").audio_b64) == b"AAAABBBB"
        assert base64.b64decode(tts.synthesize("Two", "en").audio_b64) == b"REST"        # the server hung up
        assert tts._ws is None
    finally:
        f.stop()


def test_for_call_uses_the_socket_only_when_asked(monkeypatch):
    voice = PlainVoice()
    monkeypatch.delenv("HAANJI_TTS", raising=False)
    assert isinstance(for_call(voice), StreamingTts)
    monkeypatch.setenv("HAANJI_TTS", "rest")
    assert for_call(voice) is voice
    monkeypatch.setenv("HAANJI_TTS", "ws")
    assert isinstance(for_call(voice), StreamingTts)
