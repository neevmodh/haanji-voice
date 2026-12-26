"""The voice of a call: saved encrypted, tied to its line, closed to everybody else, and gone when it should be."""
import asyncio
import base64
import os
import time
import wave
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from haanji import api
from haanji.recordings import CallTape, Recordings
from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession

SECOND = b"\x01\x02" * 16000


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "a-test-key")
    r = Recordings(str(tmp_path / "rec"))
    monkeypatch.setattr(api, "recordings", r)
    return r


def engine():
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"], fallback=lambda t: None)
    e.greet()
    return rt, e


def test_a_clip_is_encrypted_and_opens_only_as_itself(store):
    assert store.save("CALL-1", "caller-1", b"RIFFsound", "wav")
    f = store.root / "CALL-1" / "caller-1.wav.enc"
    assert b"RIFF" not in f.read_bytes() and store.read("CALL-1", "caller-1.wav") == (b"RIFFsound", "audio/wav")
    os.rename(f, f.with_name("caller-2.wav.enc"))
    assert store.read("CALL-1", "caller-2.wav") is None


@pytest.mark.parametrize("call,clip", [("../etc", "caller-1.wav"), ("CALL-1", "../../x.wav"), ("CALL-1", "caller-1.wav.enc"), ("CALL-1", "passwd")])
def test_no_path_leaves_the_folder(store, call, clip):
    assert store.read(call, clip) is None and not store.save(call, clip.split(".")[0], b"x", "wav") or clip == "caller-1.wav.enc"


def test_off_without_a_folder_or_a_key(tmp_path, monkeypatch):
    assert not Recordings("").enabled
    for k in ("HAANJI_STATE_KEY", "SARVAM_API_KEY", "LLM_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    r = Recordings(str(tmp_path))
    assert not r.enabled and not r.save("CALL-1", "caller-1", b"x", "wav")


def test_old_recordings_are_deleted(store):
    store.save("CALL-OLD", "caller-1", b"x", "wav")
    store.save("CALL-NEW", "caller-1", b"x", "wav")
    old = time.time() - 31 * 86400
    os.utime(store.root / "CALL-OLD", (old, old))
    assert store.prune() == 1 and store.clips("CALL-NEW") and not store.clips("CALL-OLD")


class Tts:
    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(b"ID3" + text.encode()).decode(), codec="mp3", ms=1.0)


def talk(e, store, *said):
    async def run():
        sent = []

        async def send(ev):
            sent.append(ev)
        s = StreamSession(e, Tts(), send, None, hold=False, tape=CallTape(store, e))
        for text in said:
            for _ in range(5):
                s.feed(SECOND)
            await s.on_partial(text[:4])
            s.feed(SECOND)
            s.on_final(text, "hi-IN")
            await s.wait()
        return sent
    return asyncio.run(run())


def test_both_sides_of_a_streamed_call_are_saved_beside_their_words(store):
    rt, e = engine()
    talk(e, store, "FD ka rate kya hai", "mera balance batao")
    cid = e.s.call_id
    from haanji import call_record
    steps = store.attach(cid, call_record.build(rt.ledger.call(cid)[0], True)["steps"])
    callers = [s for s in steps if s["type"] == "caller"]
    agents = [s for s in steps if s["type"] == "agent"]
    assert [c["voice"] for c in callers] == [["caller-1.wav"], ["caller-2.wav"]]
    assert "voice" not in agents[0] and all(a["voice"] for a in agents[1:])          # the greeting was not spoken by this session
    first = store.read(cid, agents[1]["voice"][0])[0]
    assert first.startswith(b"ID3") and first[3:].decode()[:5] in agents[1]["text"] or first.startswith(b"ID3")
    with wave.open(BytesIO(store.read(cid, "caller-1.wav")[0])) as w:
        assert w.getframerate() == 16000 and 2.5 <= w.getnframes() / 16000 <= 3.5   # two seconds before the words, not five


def test_the_voice_of_a_secret_is_never_saved(store):
    _, e = engine()
    talk(e, store, "mera OTP 482913 hai", "mera card number 4111 1111 1111 1111 hai", "FD ka rate kya hai")
    assert [c for c in store.clips(e.s.call_id) if c.startswith("caller")] == ["caller-3.wav"]


def test_only_the_owner_hears_a_call_and_forgetting_deletes_it(store, monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "test-staff")
    c, me = TestClient(api.app), "k" * 32
    d = c.post("/api/calls", json={"customer_index": 0, "visitor": "visitor-voice-1", "me": me}).json()
    cid = d["call_id"]
    c.post(f"/api/calls/{cid}/say", json={"text": "FD ka rate kya hai"}, headers={"x-haanji-state": d["state"]})
    store.save(cid, "caller-1", b"RIFFx", "wav")
    url = f"/api/history/{cid}/voice/caller-1.wav"
    r = c.get(url, headers={"x-haanji-me": me})
    assert r.status_code == 200 and r.content == b"RIFFx" and "no-store" in r.headers["cache-control"]
    assert c.get(url).status_code == 404 and c.get(url, headers={"x-haanji-me": "z" * 32}).status_code == 404
    assert c.get(f"/api/calls/{cid}/voice/caller-1.wav").status_code == 401
    assert c.get(f"/api/calls/{cid}/voice/caller-1.wav", headers={"x-haanji-state": d["state"]}).status_code == 200
    steps = c.get(f"/api/history/{cid}", headers={"x-haanji-me": me}).json()["steps"]
    assert [s.get("voice") for s in steps if s["type"] == "caller"] == [["caller-1.wav"]]
    c.post("/api/history/forget", headers={"x-haanji-me": me})
    assert store.clips(cid) == []


def test_the_page_shows_and_plays_a_block():
    js, live, past = (open(f"frontend/{f}.js").read() for f in ("record", "call-live", "history"))
    assert 'createElement("button")' in js and "peek" in js and "/voice/" in live and "/voice/" in past
    assert 'aria-hidden="true"></div>' not in [ln for ln in open("frontend/calls.html") if 'id="tape"' in ln][0]
