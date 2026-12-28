"""When Sarvam is out of credit or quota: OpenAI hears, writes and chats, and Sarvam is not asked again for a while."""
import asyncio
import json

import httpx
import pytest

from haanji.dialogue import limits, services
from haanji.voice import ears, stream
from haanji.voice.openai_ear import OpenAiRealtimeStt, clean, to_24k


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    limits.clear()
    monkeypatch.setattr(ears, "_down_until", 0.0)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    yield
    limits.clear()


class Net:
    def __init__(self, sarvam=402):
        self.sarvam, self.urls, self.bodies = sarvam, [], []

    def post(self, url, headers=None, json=None, timeout=None):
        self.urls.append(url)
        self.bodies.append(json)
        return httpx.Response(200 if "openai" in url else self.sarvam, json={}, request=httpx.Request("POST", url))


def test_words_come_from_openai_and_sarvam_rests(monkeypatch):
    monkeypatch.setenv("HAANJI_SPARE", "openai")
    net, body = Net(), {"model": "s", "temperature": 0.5, "max_tokens": 9, "messages": []}
    for _ in range(2):
        r, model = services.ask(net, "https://sarvam.example/v1", "k", body)
        assert r.status_code == 200 and model == "gpt-6-luna"
    assert sum("sarvam" in u for u in net.urls) == 1
    assert net.bodies[-1]["store"] is False and "temperature" not in net.bodies[-1]


def test_without_the_switch_nothing_goes_to_openai(monkeypatch):
    monkeypatch.delenv("HAANJI_SPARE", raising=False)
    net = Net()
    r, model = services.ask(net, "https://sarvam.example/v1", "k", {"model": "s"})
    assert (r.status_code, model) == (402, "s") and not any("openai" in u for u in net.urls)


class FakeEar:
    opened = 0

    def __init__(self, script):
        self.script = script

    async def __aenter__(self):
        type(self).opened += 1
        return self

    async def __aexit__(self, *exc):
        pass

    async def events(self):
        for ev in self.script:
            yield ev


async def _hear(ear):
    async with ear as e:
        return [ev async for ev in e.events()], e.spare


@pytest.mark.parametrize("trouble", [("closed", 1003), ("error", "No credits available.")])
def test_the_spare_ear_takes_over_in_the_middle_of_a_call(monkeypatch, trouble):
    monkeypatch.setenv("HAANJI_SPARE", "openai")
    monkeypatch.setattr(stream, "SarvamRealtimeStt", lambda *a, **k: FakeEar([trouble]))
    monkeypatch.setattr(ears, "OpenAiRealtimeStt", lambda *a, **k: FakeEar([("final", "mera balance", "hi-IN")]))
    assert asyncio.run(_hear(ears.Ear("k", {}))) == ([("closed", None)], False)
    assert asyncio.run(_hear(ears.Ear("k", {}))) == ([("final", "mera balance", "hi-IN")], True)


def test_an_ordinary_close_stays_with_sarvam(monkeypatch):
    monkeypatch.setenv("HAANJI_SPARE", "openai")
    monkeypatch.setattr(stream, "SarvamRealtimeStt", lambda *a, **k: FakeEar([("closed", 1008)]))
    for _ in range(2):
        assert asyncio.run(_hear(ears.Ear("k", {}))) == ([("closed", 1008)], False)


def test_openai_events_become_the_same_ones():
    s = OpenAiRealtimeStt("k")
    delta = {"type": "conversation.item.input_audio_transcription.delta", "item_id": "a"}
    assert s._parse(json.dumps({**delta, "delta": "मेरा "})) == ("partial", "मेरा ")
    assert s._parse(json.dumps({**delta, "delta": "बैलेंस"})) == ("partial", "मेरा बैलेंस")
    done = {"type": "conversation.item.input_audio_transcription.completed", "item_id": "a", "transcript": "चार आठ दो एक।"}
    assert s._parse(json.dumps({**done, "languages": [{"code": "en"}]})) == ("final", "चार आठ दो एक", None)
    assert s._parse(json.dumps({**done, "languages": [{"code": "hi"}]})) == ("final", "चार आठ दो एक", "hi-IN")
    assert clean("a।  b") == "a b"


def test_the_sound_is_a_straight_line_between_samples():
    import array
    out, last = to_24k(array.array("h", [300, 600, 900, 1200]).tobytes(), 0)
    assert list(array.array("h", out)) == [0, 200, 400, 600, 800, 1000] and last == 1200
