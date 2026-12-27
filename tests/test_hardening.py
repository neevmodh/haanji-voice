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
    closed = [e for e in api.rt.ledger.events(cid) if e["event"] == "call_closed"]
    assert closed, "the ledger must record how the call ended"


def test_an_ended_call_is_kept_five_minutes_then_dropped():
    c = TestClient(api.app)
    cid = _start(c)["call_id"]
    api.calls[cid].hangup()
    api.call_seen[cid] = 5000.0
    assert cid not in api.evict_calls(now=5000.0 + api.ENDED_KEEP_S - 1)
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


def test_after_every_sentence_the_listener_is_open_to_any_language():
    from haanji.voice.stream import SarvamRealtimeStt, SttSupervisor
    sent = []

    class Stt(SarvamRealtimeStt):
        async def __aenter__(self):
            async def send(m):
                sent.append(json.loads(m))
            self._ws = type("Ws", (), {"send": staticmethod(send)})()
            return self

        async def __aexit__(self, *exc):
            pass

        async def events(self):
            yield ("final", "Maru balance ketlu che?", "en-IN")
            yield ("final", "What is my balance?", "gu-IN")
            yield ("closed", None)

    async def go():
        from test_turns import make
        rt, out, s = make()
        await SttSupervisor(lambda: Stt("k"), s)._once()
        await s.wait()
    asyncio.run(go())
    assert sent == [{"event": "config.update", "language_code": "auto"}] * 2
    assert "language_code=auto" in Stt("k")._url() and "mode=translit" in Stt("k")._url()


def test_rest_turns_take_the_same_per_call_lock_as_the_stream():
    c = TestClient(api.app)
    started = _start(c)
    cid = started["call_id"]
    seen = []
    orig = api.calls[cid].handle
    api.calls[cid].handle = lambda text, **kw: (seen.append(api.call_lock(cid).locked()), orig(text, **kw))[1]
    c.post(f"/api/calls/{cid}/say", json={"text": "mera balance batao"}, headers={"X-HaanJi-State": started["state"]})
    assert seen == [True]


def test_mulaw_8k_becomes_pcm_16k():
    import struct
    from haanji.voice.telephony import STT_FORMAT, mulaw8k_to_pcm16k
    assert STT_FORMAT == {"encoding": "linear16", "sample_rate": 16000}
    pcm = mulaw8k_to_pcm16k(bytes([0xFF, 0x80, 0x00]))             # silence, loudest positive, loudest negative
    samples = struct.unpack("<5h", pcm)
    assert len(pcm) == 10                                           # n samples in, 2n-1 out, 2 bytes each
    assert samples[0] == 0 and samples[2] == 32124 and samples[4] == -32124
    assert samples[1] == 32124 // 2 and samples[3] == (32124 - 32124) // 2
    assert mulaw8k_to_pcm16k(b"") == b""



def test_an_unreachable_database_falls_back_to_the_local_ledger(tmp_path):
    import haanji.api as api
    r = api._runtime("postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1", str(tmp_path / "led.sqlite"))
    assert r.ledger.backend == "sqlite"
    from fastapi.testclient import TestClient
    h = TestClient(api.app).get("/api/health").json()
    assert h["ok"] and h["ledger_store"] == "sqlite"
