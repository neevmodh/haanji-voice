import asyncio
import base64
from types import SimpleNamespace

import pytest

from haanji.runtime import Runtime
from haanji.voice.chunking import sentences
from haanji.voice.sarvam import SarvamError
from haanji.voice.stream import StreamSession


class FakeTts:
    def __init__(self, fail=False):
        self.said, self.fail = [], fail

    def synthesize(self, text, lang, **kw):
        if self.fail:
            raise SarvamError("down")
        self.said.append(text)
        return SimpleNamespace(audio_b64=base64.b64encode(text.encode()).decode(), codec="mp3")


def make(tts=None, **kw):
    rt = Runtime.create()
    e = rt.new_call(None)
    out = []

    async def send(m):
        out.append(m)
    return rt, e, out, StreamSession(e, tts or FakeTts(), send, rt.ledger, **kw)


def test_sentences_join_short_openers():
    assert sentences("Ho gaya. Aapka card block ho gaya hai. Aur kuch?") == [
        "Ho gaya. Aapka card block ho gaya hai.", "Aur kuch?"]
    assert sentences("") == []


def test_turn_streams_reply_then_audio_per_sentence():
    async def go():
        rt, e, out, s = make()
        await s.greet()
        out.clear()
        s.on_final("senior citizen ke liye ek saal ka FD rate kya hai", "hi-IN")
        await s.wait()
        return rt, out
    rt, out = asyncio.run(go())
    kinds = [m["type"] for m in out]
    assert kinds[0] == "heard" and kinds[1] == "reply" and "audio" in kinds
    assert next(m for m in out if m["type"] == "reply")["move"] == "ANSWER"
    assert any(ev["event"] == "latency" and "first_audio_ms" in ev["payload"] for ev in rt.ledger.events())


def test_barge_in_stops_speech_and_is_measured():
    class Slow(FakeTts):
        def synthesize(self, text, lang, **kw):
            import time
            time.sleep(0.05)
            return super().synthesize(text, lang)

    async def go():
        rt, e, out, s = make(Slow())
        s.on_final("mera balance kitna hai", None)
        while not s.speaking:
            await asyncio.sleep(0.005)
        await s.on_partial("ruko")
        await s.wait()
        return rt, out, s
    rt, out, s = asyncio.run(go())
    assert out[-1]["type"] == "stop" and not s.speaking
    assert any(ev["payload"].get("name") == "barge_in_server_ms" for ev in rt.ledger.events())


def test_noise_does_not_interrupt():
    async def go():
        rt, e, out, s = make()
        s.speaking = True
        await s.on_partial("a")
        return out
    assert asyncio.run(go()) == []


def test_slow_engine_plays_filler():
    async def go():
        rt, e, out, s = make(filler_after=0.01)
        real = e.handle

        def slow(text, lang_hint=None):
            import time
            time.sleep(0.1)
            return real(text, lang_hint=lang_hint)
        e.handle = slow
        s.on_final("mera balance kitna hai", None)
        await s.wait()
        return out
    assert any(m.get("tag") == "filler" for m in asyncio.run(go()))


def test_tts_failure_falls_back_to_text():
    async def go():
        rt, e, out, s = make(FakeTts(fail=True))
        await s.greet()
        return out
    out = asyncio.run(go())
    assert any(m["type"] == "audio" and m["audio_b64"] is None and m["text"] for m in out)


def test_keypad_digits_never_reach_logs_or_messages():
    async def go():
        rt, e, out, s = make()
        s.on_final("mera card block karo", None)
        await s.wait()
        s.on_keypad("123456")
        await s.wait()
        return rt, out
    rt, out = asyncio.run(go())
    assert "123456" not in repr(out) and "123456" not in repr(rt.ledger.events())


def test_stream_route_refuses_without_server_voice():
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from haanji.api import app
    c = TestClient(app)
    started = c.post("/api/calls", json={"customer_index": 0}).json()
    call = started["call_id"]
    with pytest.raises(WebSocketDisconnect) as exc:
        with c.websocket_connect(f"/api/calls/{call}/stream") as ws:
            ws.send_json({"type": "auth", "state": started["state"]})
            ws.receive_json()
    assert exc.value.code == 4503
    assert c.get("/api/voice/status").json()["streaming"] is False


def test_analytics_reports_streaming_latency_and_barge_in():
    from haanji.ledger.analytics import compute

    async def go():
        rt, e, out, s = make()
        s.on_final("mera balance kitna hai", None)
        await s.wait()
        s.speaking = True
        await s.barge_in()
        return rt
    rt = asyncio.run(go())
    a = compute(rt.ledger.events())
    assert a["latency_ms"]["first_audio_ms"]["n"] == 1
    assert a["barge_in_server_ms"]["n"] == 1


def test_turn_trace_exports_timings_only(monkeypatch):
    from haanji import turn_trace
    spans = []

    class Span:
        def set_attributes(self, attrs):
            self.attrs = attrs

        def end(self):
            spans.append(self.attrs)

    monkeypatch.setattr(turn_trace, "_tracer", lambda: SimpleNamespace(start_span=lambda name: Span()))

    async def go():
        rt, e, out, s = make()
        handle = e.handle

        def measured(*args, **kwargs):
            rt.ledger.append("llm_turn", {"call_id": e.s.call_id, "ms": 12, "text": "private"})
            return handle(*args, **kwargs)

        monkeypatch.setattr(e, "handle", measured)
        await s.on_partial("my account")
        s.on_final("what is my balance")
        await s.wait()
        s.on_keypad("123456")
        await s.wait()
        assert rt.ledger.verify()[0]

    asyncio.run(go())
    assert len(spans) == 2
    assert spans[0]["haanji.stt_last_partial_to_final_ms"] >= 0
    assert spans[0]["haanji.llm_ms"] == 12 and spans[0]["haanji.tts_ms"] > 0
    assert "haanji.stt_last_partial_to_final_ms" not in spans[1]
    assert all(type(v) in (float, bool) for span in spans for v in span.values())


def test_broken_tracing_does_not_swallow_application_errors(monkeypatch):
    from haanji import turn_trace
    monkeypatch.setattr(turn_trace, "_tracer", lambda: object())
    with pytest.raises(ValueError, match="application"):
        with turn_trace.turn(None):
            raise ValueError("application")


def test_real_tracing_sdk_exports_only_numeric_metrics(monkeypatch):
    pytest.importorskip("opentelemetry.sdk.trace")
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from haanji import turn_trace

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(turn_trace, "_tracer", lambda: provider.get_tracer("test"))
    with pytest.raises(RuntimeError):
        with turn_trace.turn(13.0):
            turn_trace.record_ms("tts", 14)
            turn_trace.record_ms("tts", 7)
            raise RuntimeError("sensitive detail")
    span, = exporter.get_finished_spans()
    assert span.name == "haanji.stream.turn" and not span.events
    assert dict(span.attributes) == {"haanji.stt_last_partial_to_final_ms": 13.0, "haanji.tts_ms": 21.0,
                                     "haanji.llm_ms": 0.0, "haanji.completed": False}
    provider.shutdown()


def test_a_looked_up_answer_starts_with_a_short_sound_on_every_second_turn():
    async def go():
        rt, e, out, s = make()
        await s.greet()
        tags = []
        for text in ("one year fd rate", "senior citizen fd rate", "home loan rate", "what can you do"):
            out.clear()
            s.on_final(text, None)
            await s.wait()
            tags.append([base64.b64decode(m["audio_b64"]).decode() for m in out if m.get("tag") == "filler"])
        return tags
    first, second, third, small_talk = asyncio.run(go())
    assert first and third and first != third and not second and not small_talk


def test_the_waiting_line_changes():
    async def go():
        rt, e, out, s = make()
        for _ in range(3):
            await s._filler()
        return [base64.b64decode(m["audio_b64"]).decode() for m in out if m.get("tag") == "filler"]
    assert len(set(asyncio.run(go()))) == 3


def test_cutting_in_during_the_short_sound_leaves_nothing_stuck():
    class Slow(FakeTts):
        def synthesize(self, text, lang, **kw):
            import time
            time.sleep(0.1)
            return super().synthesize(text, lang)

    async def go():
        rt, e, out, s = make(Slow())
        s.on_final("one year fd rate", None)
        while not any(m["type"] == "reply" for m in out):
            await asyncio.sleep(0.005)
        s._turn.cancel()
        await s.wait()
        return s.speaking
    assert asyncio.run(go()) is False
