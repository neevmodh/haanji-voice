"""#64: ended and idle calls are evicted and closed in the ledger, the stream socket needs the call's state, sockets are
rate limited per IP, engine calls share one lock per call, and a regional language reconfigures the live speech socket."""
import asyncio
import json
import threading

import pytest
from fastapi.testclient import TestClient

import haanji.api as api
from test_stt_supervisor import FakeStt, _patch


def _start(c):
    return c.post("/api/calls", json={"customer_index": 0}).json()


def test_an_idle_call_is_evicted_and_closed_in_the_ledger():
    c = TestClient(api.app)
    cid = _start(c)["call_id"]
    t0 = api.call_seen[cid] if cid in api.call_seen else 1000.0
    api.call_seen[cid] = 1000.0
    assert api.evict_calls(now=1000.0 + api.IDLE_KEEP_S - 1) == [] and cid in api.calls
    assert cid in api.evict_calls(now=1000.0 + api.IDLE_KEEP_S + 1)
    assert cid not in api.calls and cid not in api.call_locks
    closed = [e for e in api.rt.ledger.events() if e["payload"].get("call_id") == cid and "outcome" in e["payload"]]
    assert closed, "the ledger must record how the call ended"


def test_an_ended_call_is_kept_five_minutes_then_dropped():
    c = TestClient(api.app)
    cid = _start(c)["call_id"]
    api.calls[cid].hangup()
    api.call_seen[cid] = 5000.0
    assert api.evict_calls(now=5000.0 + api.ENDED_KEEP_S - 1) == []
    assert cid in api.evict_calls(now=5000.0 + api.ENDED_KEEP_S + 1)


def test_the_stream_socket_without_a_valid_state_closes_4401(monkeypatch):
    api_, _ = _patch(monkeypatch, [FakeStt([], hold=True)])
    c = TestClient(api_.app)
    started = _start(c)
    other = _start(c)
    for first in ({"type": "hello"}, {"type": "auth", "state": "garbage"},
                  {"type": "auth", "state": other["state"]}):         # another call's state is not this call's
        with c.websocket_connect(f"/api/calls/{started['call_id']}/stream") as ws:
            ws.send_json(first)
            with pytest.raises(Exception) as exc:
                ws.receive_json()
        assert "4401" in repr(exc.value) or getattr(exc.value, "code", None) == 4401


def test_too_many_sockets_from_one_ip_are_refused():
    ip = "203.0.113.9"
    for _ in range(api.WS_MAX_PER_IP):
        assert api.ws_admit(ip, now=10.0)
    assert not api.ws_admit(ip, now=11.0)                  # five open at once
    for _ in range(api.WS_MAX_PER_IP):
        api.ws_release(ip)
    for i in range(api.WS_PER_MINUTE - api.WS_MAX_PER_IP):
        assert api.ws_admit(ip, now=12.0 + i) and not api.ws_release(ip)
    assert not api.ws_admit(ip, now=30.0)                  # too many in a minute
    assert api.ws_admit(ip, now=200.0)                     # and it clears


def test_the_stream_socket_is_refused_over_the_ip_limit(monkeypatch):
    api_, _ = _patch(monkeypatch, [])
    monkeypatch.setattr(api_, "ws_admit", lambda ip, now=None: False)
    c = TestClient(api_.app)
    started = _start(c)
    with c.websocket_connect(f"/api/calls/{started['call_id']}/stream") as ws:
        with pytest.raises(Exception) as exc:
            ws.receive_json()
    assert "4429" in repr(exc.value) or getattr(exc.value, "code", None) == 4429


def test_a_turn_holds_the_calls_lock():
    from test_turns import make
    lock = threading.Lock()
    rt, out, s = make(lock=lock)
    seen = []
    orig = s.e.handle
    s.e.handle = lambda text, **kw: (seen.append(lock.locked()), orig(text, **kw))[1]

    async def go():
        s.on_final("mera balance kitna hai")
        await s.wait()
    asyncio.run(go())
    assert seen == [True]


def test_the_first_gujarati_final_updates_the_speech_socket():
    from haanji.voice.stream import SarvamRealtimeStt, SttSupervisor
    sent = []

    class Ws:
        async def send(self, m):
            sent.append(json.loads(m))
    stt = SarvamRealtimeStt("k")
    stt._ws = Ws()

    async def go():
        from test_turns import make
        rt, out, s = make()
        sup = SttSupervisor(lambda: stt, s)
        sup._stt = stt
        s.on_language = lambda lang: asyncio.create_task(sup.reconfigure(lang))
        s.on_final("મારું બેલેન્સ કેટલું છે", "gu-IN")
        s.on_final("મારું કાર્ડ બ્લોક કરો", "gu-IN")          # a second time: no second update
        await asyncio.sleep(0.05)
    asyncio.run(go())
    assert sent == [{"event": "config.update", "language_code": "gu-IN", "mode": "transcribe"}]
