"""#68: the speech-to-text socket is reopened when Sarvam closes it, and a quiet caller is asked, then released."""
import asyncio
import base64
import json
from types import SimpleNamespace

import pytest

from haanji.runtime import Runtime
from haanji.voice.sarvam import SarvamError
from haanji.voice.stream import SttSupervisor, StreamSession, watch_caller


class Tts:
    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(b"x" * 400).decode(), codec="mulaw")


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


class FakeStt:
    """One scripted connection: yields its events, then closes (or holds the socket open)."""
    made: list = []

    def __init__(self, script, hold=False, fail_connect=False):
        self.script, self.hold, self.fail_connect, self.sent = script, hold, fail_connect, []
        FakeStt.made.append(self)

    async def __aenter__(self):
        if self.fail_connect:
            raise SarvamError("connect failed")
        return self

    async def __aexit__(self, *exc):
        return None

    async def send_audio(self, pcm):
        self.sent.append(pcm)
        return True

    async def events(self):
        for ev in self.script:
            yield ev
        if self.hold:
            await asyncio.Event().wait()


def setup(conns):
    FakeStt.made = []
    pending = list(conns)
    rt = Runtime.create()
    e = rt.new_call(None)
    out, clock = [], Clock()

    async def send(m):
        out.append(m)
    session = StreamSession(e, Tts(), send, rt.ledger, clock=clock)
    return rt, e, out, clock, session, lambda: pending.pop(0)


def metrics(rt, name):
    return [ev["payload"] for ev in rt.ledger.events() if ev["payload"].get("name") == name]


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 10))


async def no_sleep(_s):
    return None


@pytest.mark.parametrize("code", [1008, 1011, 1013, None])
def test_a_transient_close_reconnects_and_the_next_sentence_is_understood(code):
    async def go():
        rt, e, out, clock, session, nxt = setup([])
        conns = [FakeStt([("closed", code)]), FakeStt([("final", "mera balance kitna hai", None)], hold=True)]
        sup = SttSupervisor(lambda: conns.pop(0), session, sleep=no_sleep, clock=clock)
        task = asyncio.create_task(sup.run())
        while not any(m["type"] == "heard" for m in out):
            await asyncio.sleep(0.01)
        task.cancel()
        await session.wait()
        return rt, out
    rt, out = run(go())
    assert any(m["type"] == "heard" for m in out)
    assert len(metrics(rt, "stt_reconnect")) == 1


@pytest.mark.parametrize("code", [1003, 4000])
def test_a_refusal_is_not_retried_the_caller_hears_the_fallback_and_is_transferred(code):
    async def go():
        rt, e, out, clock, session, nxt = setup([])
        made = []
        conns = [FakeStt([("closed", code)])]
        sup = SttSupervisor(lambda: made.append(1) or conns.pop(0), session, sleep=no_sleep, clock=clock)
        result = await sup.run()
        return rt, e, out, result, made
    rt, e, out, result, made = run(go())
    assert result == "unavailable" and len(made) == 1
    reply = next(m for m in out if m["type"] == "reply")
    assert reply["move"] == "TRANSFER" and "team" in reply["text"].lower()
    assert e.ended and e.outcome == "transferred"
    ev = [x["payload"] for x in rt.ledger.events() if x["event"] == "voice_error"]
    assert ev and ev[0]["code"] == code
    assert any(m["type"] == "ended" for m in out)


def test_retries_run_out_after_three_in_a_minute_with_growing_waits():
    async def go():
        rt, e, out, clock, session, nxt = setup([])
        waits, made = [], []

        async def sleep(s):
            waits.append(s)
            clock.t += s

        def make():
            made.append(1)
            return FakeStt([], fail_connect=True)
        sup = SttSupervisor(make, session, sleep=sleep, clock=clock)
        return await sup.run(), waits, made, e
    result, waits, made, e = run(go())
    assert result == "unavailable" and waits == [0.5, 1.0, 2.0] and len(made) == 4
    assert e.outcome == "transferred"


def test_audio_during_a_reconnect_is_kept_for_two_seconds_and_sent_after():
    async def go():
        rt, e, out, clock, session, nxt = setup([])
        second = FakeStt([], hold=True)
        conns = [FakeStt([("closed", 1008)]), second]

        async def sleep(_s):          # the caller keeps talking while we reconnect
            for i in range(5):
                await sup.send_audio(bytes([i]) * 1000)
        sup = SttSupervisor(lambda: conns.pop(0), session, sleep=sleep, clock=clock, bytes_per_s=1000)
        task = asyncio.create_task(sup.run())
        await asyncio.sleep(0.05)
        task.cancel()
        return second
    second = run(go())
    assert b"".join(second.sent) == bytes([3]) * 1000 + bytes([4]) * 1000    # only the last 2 s


def test_sending_audio_on_a_dead_socket_never_raises():
    class Dead(FakeStt):
        async def send_audio(self, pcm):
            raise ConnectionError("closed")

    async def go():
        rt, e, out, clock, session, nxt = setup([])
        sup = SttSupervisor(lambda: Dead([]), session, sleep=no_sleep, clock=clock)
        sup._stt = Dead([])
        await sup.send_audio(b"abc")
        return sup._buf
    assert list(run(go())) == [b"abc"]


def test_a_recoverable_error_event_is_logged_and_the_call_goes_on():
    async def go():
        rt, e, out, clock, session, nxt = setup([])
        conn = FakeStt([("error", "hiccup"), ("final", "mera balance kitna hai", None)], hold=True)
        sup = SttSupervisor(lambda: conn, session, sleep=no_sleep, clock=clock)
        task = asyncio.create_task(sup.run())
        while not any(m["type"] == "heard" for m in out):
            await asyncio.sleep(0.01)
        task.cancel()
        await session.wait()
        return rt
    assert len(metrics(run(go()), "stt_error")) == 1


# ---------------------------------------------------------------- caller away
def _watch(after=15.0):
    rt, e, out, clock, session, nxt = setup([])

    async def sleep(s):
        clock.t += s
        await asyncio.sleep(0)
    return rt, e, out, clock, session, sleep


def _texts(out):
    return [m["text"] for m in out if m["type"] == "reply"]


def test_a_silent_caller_is_asked_twice_then_released_with_outcome_caller_away():
    async def go():
        rt, e, out, clock, session, sleep = _watch()
        await watch_caller(session, 15, sleep=sleep)
        return rt, e, out, clock
    rt, e, out, clock = run(go())
    assert len(_texts(out)) == 3 and e.outcome == "caller_away" and e.ended
    assert any(m["type"] == "ended" for m in out)
    assert 44 <= clock.t - 100 <= 50                       # three quiet stretches of about 15 s


def test_speaking_up_resets_the_count():
    async def go():
        rt, e, out, clock, session, sleep = _watch()
        task = asyncio.create_task(watch_caller(session, 15, sleep=sleep))
        while len(_texts(out)) < 2:
            await asyncio.sleep(0)
        session.on_final("haan main hoon", None)
        await session.wait()
        n = len(_texts(out))
        while len(_texts(out)) < n + 2:
            await asyncio.sleep(0)
        ended = e.ended
        await task
        return ended, e
    ended, e = run(go())
    assert not ended and e.outcome == "caller_away"        # only closed after three more silent stretches


def test_the_timer_waits_while_haanji_speaks_and_during_keypad_entry():
    async def go():
        rt, e, out, clock, session, sleep = _watch()
        session._sending = True
        task = asyncio.create_task(watch_caller(session, 15, sleep=sleep))
        for _ in range(60):
            await asyncio.sleep(0)
        quiet_while_speaking = _texts(out)
        session._sending = False
        e.awaiting = "otp"
        for _ in range(60):
            await asyncio.sleep(0)
        quiet_on_keypad = _texts(out)
        task.cancel()
        return quiet_while_speaking, quiet_on_keypad
    a, b = run(go())
    assert a == [] and b == []


def test_the_away_check_does_not_pollute_the_first_audio_latency():
    async def go():
        rt, e, out, clock, session, sleep = _watch()
        await watch_caller(session, 15, sleep=sleep)
        return rt
    rt = run(go())
    assert not any(ev["event"] == "latency" for ev in rt.ledger.events())


# ---------------------------------------------------------------- the real client's event stream
class _Ws:
    def __init__(self, msgs, close_code=None, boom=None):
        self.msgs, self.close_code, self.boom = msgs, close_code, boom

    def __aiter__(self):
        return self._it()

    async def _it(self):
        for m in self.msgs:
            yield json.dumps(m)
        if self.boom:
            raise self.boom


def _events(ws):
    from haanji.voice.stream import SarvamRealtimeStt
    stt = SarvamRealtimeStt("k")
    stt._ws = ws

    async def go():
        return [ev async for ev in stt.events()]
    return run(go())


def test_the_real_client_reports_closed_once_at_the_end_not_after_every_message():
    out = _events(_Ws([{"event": "transcript.partial", "data": {"transcript": "ha"}},
                       {"event": "transcript.final", "data": {"transcript": "haan", "language_code": "hi-IN"}},
                       {"event": "error", "data": {"message": "hiccup"}},
                       {"event": "something.else"}], close_code=1008))
    assert out == [("partial", "ha"), ("final", "haan", "hi-IN"), ("error", "hiccup"), ("closed", 1008)]


def test_the_current_realtime_format_with_text_and_language_at_the_top_level_is_read():
    # Sarvam's realtime socket (Dec 2026) sends the words as "text" and the language as "language", not nested
    # under "data" as "transcript" and "language_code". Reading only the old names made every sentence empty.
    out = _events(_Ws([{"event": "transcript.partial", "utterance_idx": 0, "text": "Mera", "language": "en-IN"},
                       {"event": "transcript.final", "utterance_idx": 0, "text": "Mera card kho gaya hai, block karo.",
                        "language": "hi-IN", "language_confidence": 0.97}], close_code=1000))
    assert out == [("partial", "Mera"), ("final", "Mera card kho gaya hai, block karo.", "hi-IN"), ("closed", 1000)]


def test_a_connection_that_dies_is_a_closed_event_with_the_code_if_there_is_one():
    err = RuntimeError("gone")
    err.rcvd = SimpleNamespace(code=1011)
    assert _events(_Ws([], boom=err)) == [("closed", 1011)]
    assert _events(_Ws([], boom=RuntimeError("no code"))) == [("closed", None)]


# ---------------------------------------------------------------- both WebSocket endpoints, with a fake socket
class _Voice:
    enabled, key = True, "k"

    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(b"x" * 400).decode(), codec=kw.get("codec", "mp3"))


def _patch(monkeypatch, scripts):
    import haanji.api as api
    import haanji.voice.stream as stream
    monkeypatch.setattr(api, "voice", _Voice())
    conns = list(scripts)
    made = []

    def factory(*a, **k):
        made.append(1)
        return conns.pop(0) if conns else FakeStt([], hold=True)
    monkeypatch.setattr(stream, "SarvamRealtimeStt", factory)

    async def instant(_s):
        return None
    real = stream.SttSupervisor.__init__

    def quick(self, *a, **k):
        real(self, *a, **{**k, "sleep": instant})
    monkeypatch.setattr(stream.SttSupervisor, "__init__", quick)
    return api, made


def test_web_call_survives_a_1008_close_and_understands_the_next_sentence(monkeypatch):
    from fastapi.testclient import TestClient
    api, made = _patch(monkeypatch, [FakeStt([("closed", 1008)]),
                                     FakeStt([("final", "mera balance kitna hai", None)], hold=True)])
    c = TestClient(api.app)
    started = c.post("/api/calls", json={"customer_index": 0}).json()
    call = started["call_id"]
    with c.websocket_connect(f"/api/calls/{call}/stream") as ws:
        ws.send_json({"type": "auth", "state": started["state"]})
        seen = []
        for _ in range(40):
            m = ws.receive_json()
            seen.append(m["type"])
            if m["type"] == "heard":
                break
            ws.send_bytes(b"\x00" * 64)
    assert "heard" in seen and len(made) == 2
    assert any(ev["event"] == "voice_metric" and ev["payload"]["name"] == "stt_reconnect"
               for ev in api.rt.ledger.events(call))


def test_web_call_with_a_refused_socket_ends_with_the_fallback_and_a_transfer(monkeypatch):
    from fastapi.testclient import TestClient
    api, made = _patch(monkeypatch, [FakeStt([("closed", 1003)])])
    c = TestClient(api.app)
    started = c.post("/api/calls", json={"customer_index": 0}).json()
    call = started["call_id"]
    replies = []
    with c.websocket_connect(f"/api/calls/{call}/stream") as ws:
        ws.send_json({"type": "auth", "state": started["state"]})
        for _ in range(60):
            m = ws.receive_json()
            if m["type"] == "reply":
                replies.append(m)
            if m["type"] == "ended":
                break
            ws.send_bytes(b"\x00" * 64)
    assert replies[-1]["move"] == "TRANSFER" and replies[-1]["ended"]
    assert any(ev["event"] == "voice_error" and ev["payload"]["code"] == 1003 for ev in api.rt.ledger.events(call))


def test_phone_call_with_a_refused_socket_hears_the_fallback_then_the_line_drops(monkeypatch):
    from fastapi.testclient import TestClient
    api, made = _patch(monkeypatch, [FakeStt([("closed", 4000)])])
    c = TestClient(api.app)
    with c.websocket_connect("/telephony/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "MZ1",
                                                            "customParameters": {"from": "+919876543210"}}}))
        media = 0
        for _ in range(80):
            try:
                m = ws.receive_json()
            except Exception:  # noqa: BLE001 - the server closed the line
                break
            media += m.get("event") == "media"
            ws.send_text(json.dumps({"event": "media", "media": {"payload": base64.b64encode(b"\x00" * 16).decode()}}))
    ends = [ev for ev in api.rt.ledger.events() if ev["event"] == "voice_error" and ev["payload"]["code"] == 4000]
    assert ends and media >= 2 and not made[2:]


def test_caller_away_shows_in_the_analytics_outcomes_and_is_not_counted_as_resolved():
    from haanji.ledger.analytics import compute

    async def go():
        rt, e, out, clock, session, sleep = _watch()
        session.on_final("namaste", None)      # a real caller turn, so the call is counted
        await session.wait()
        session.speaking = False
        session._marks.clear()
        await watch_caller(session, 15, sleep=sleep)
        return rt
    a = compute(run(go()).ledger.events())
    assert a["outcomes"].get("caller_away") == 1 and a["containment_pct"] == 0
