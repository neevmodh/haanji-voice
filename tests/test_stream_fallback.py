"""A streaming call survives its speech provider: a spare voice speaks, the page goes on turn by turn, and a dropped
line leaves the call open for a while."""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from haanji.voice.elevenlabs import ElevenLabsVoice, SpareVoice
from haanji.voice.sarvam import SarvamError, TtsResult
from test_stt_supervisor import FakeStt, _patch


class Voice:
    def __init__(self, name, error=None):
        self.name, self.error, self.asked, self.closed = name, error, 0, False

    def synthesize(self, *a, **kw):
        self.asked += 1
        if self.error:
            raise self.error
        return TtsResult(self.name, "mp3", 1.0)

    def close(self):
        self.closed = True


@pytest.mark.parametrize("error", [SarvamError("text-to-speech 402: no credits"), httpx.ConnectTimeout("slow")])
def test_the_spare_voice_says_what_the_first_cannot(error):
    first, spare, switched = Voice("first", error), Voice("spare"), []
    v = SpareVoice(first, spare, lambda: switched.append(1))
    assert [v.synthesize("hello", "en").audio_b64 for _ in range(4)] == ["spare"] * 4
    assert first.asked == 2 and switched == [1]            # not asked for ever, and logged once
    v.close()
    assert first.closed


def test_one_bad_sentence_does_not_drop_the_first_voice():
    first, spare = Voice("first", SarvamError("busy")), Voice("spare")
    v = SpareVoice(first, spare)
    v.synthesize("a", "en")
    first.error = None
    assert v.synthesize("b", "en").audio_b64 == "first" and v.failures == 0


def test_both_voices_down_is_a_voice_error_not_a_crash():
    v = SpareVoice(Voice("first", SarvamError("x")), Voice("spare", httpx.ReadTimeout("y")))
    with pytest.raises(SarvamError):
        v.synthesize("a", "en")


def test_the_spare_speaks_phone_audio():
    seen = {}

    def answer(req):
        seen.update(req.url.params)
        return httpx.Response(200, content=b"\xff\xff")
    v = ElevenLabsVoice("k", httpx.Client(base_url="https://x.test", transport=httpx.MockTransport(answer)))
    r = v.synthesize("hello", "en", codec="mulaw", sample_rate=8000)
    assert seen["output_format"] == "ulaw_8000" and r.codec == "mulaw" and r.audio_b64 == "//8="


def _call(c):
    return c.post("/api/calls", json={"customer_index": 0}).json()


def test_lost_speech_recognition_switches_the_page_and_keeps_the_call(monkeypatch):
    api, _ = _patch(monkeypatch, [FakeStt([("closed", 1003)])])
    c = TestClient(api.app)
    started = _call(c)
    with c.websocket_connect(f"/api/calls/{started['call_id']}/stream") as ws:
        ws.send_text(json.dumps({"type": "auth", "state": started["state"]}))
        kinds = []
        while "switch" not in kinds:
            kinds.append(ws.receive_json()["type"])
    assert "ended" not in kinds
    r = c.post(f"/api/calls/{started['call_id']}/say", json={"text": "mera balance batao"})
    assert r.status_code == 200 and not r.json()["ended"]


@pytest.mark.parametrize("returned", [False, True])
def test_a_dropped_line_is_hung_up_only_if_nobody_returns(monkeypatch, returned):
    import haanji.api as api
    monkeypatch.setattr(api, "STREAM_GRACE_S", 0.05)
    cid = _call(TestClient(api.app))["call_id"]

    async def go():
        api._hang_up_if_nobody_returns(cid)
        assert not api.calls[cid].ended
        if returned:
            api.call_seen[cid] = time.time() + 1
        await asyncio.sleep(0.15)
    asyncio.run(go())
    assert api.calls[cid].ended is not returned


def test_hanging_up_on_the_page_still_ends_the_call(monkeypatch):
    api, _ = _patch(monkeypatch, [FakeStt([], hold=True)])
    c = TestClient(api.app)
    started = _call(c)
    with c.websocket_connect(f"/api/calls/{started['call_id']}/stream") as ws:
        ws.send_text(json.dumps({"type": "auth", "state": started["state"]}))
        ws.receive_json()
        ws.send_text(json.dumps({"type": "hangup"}))
        for _ in range(100):
            if api.calls[started["call_id"]].ended:
                break
            time.sleep(0.02)
        assert api.calls[started["call_id"]].ended


def test_the_page_leaves_the_stream_without_hanging_up():
    app, js = Path("frontend/app.js").read_text(), Path("frontend/stream-voice.js").read_text()
    leave = app[app.index("function leaveStream()"):][:420]
    assert "StreamVoice.stop(true)" in leave and "startServerVoice()" in leave
    assert "!keepCall" in js and "ws.onclose = null" in js
