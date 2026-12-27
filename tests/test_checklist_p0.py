"""The finale checklist of 27 December 2026: understanding, pauses, first sound, staff roles."""
import asyncio
import base64
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

import haanji.api as api
from haanji.bench_calls import measure_pauses
from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession, _to_keep

BENCH = Path(__file__).resolve().parents[1] / "bench"


@pytest.mark.parametrize("name", ["heldout_e", "heldout_f"])
def test_the_rules_are_never_sure_and_wrong_about_these_phrases(name):
    """'Another person's balance' is caught by the input guard before the rules are used, so it is left out here."""
    wrong = [(c["text"], c["intent"], got) for c in yaml.safe_load((BENCH / f"{name}.yaml").read_text())
             if (got := parse(c["text"]).intent) not in (c["intent"], "unknown") and c["intent"] != "social_engineering"]
    assert not wrong


@pytest.mark.parametrize("text, intent", [
    ("mera card band kar do", "block_card"), ("debit card block karo", "block_card"), ("card mil gaya chalu kar do", "unblock_card"),
    ("mere home loan ki EMI kab hai", "loan_info"), ("meri FD par kitna interest mil raha hai", "fd_info")])
def test_the_new_shapes_do_not_take_what_was_right(text, intent):
    assert parse(text).intent == intent


@pytest.mark.parametrize("name", ["pauses", "pauses_b"])
def test_a_caller_who_pauses_is_rarely_cut_off_and_a_complete_sentence_rarely_waits(name):
    r = measure_pauses(BENCH / f"{name}.yaml")
    assert r["false_cut_with_hold_pct"] < 5 and r["wasted_hold_pct"] <= 5


class Slow:
    """A voice whose first piece is ready at once and the rest much later."""
    asked: list = []

    def pieces(self, text, lang, pace=None, codec="mulaw"):
        import time
        self.asked.append(codec)

        def go():
            yield b"\x01\x00" * 4800
            time.sleep(0.4)
            yield b"\x01\x00" * 4800
        return go()

    def synthesize(self, text, lang, **k):                  # only the short "Dekhiye." before an answer comes whole
        assert len(text.split()) <= 3, "the whole sentence must not be waited for"
        return SimpleNamespace(audio_b64="eA==", codec="mp3")


@pytest.mark.parametrize("web", [True, False])
def test_the_wait_is_measured_to_the_first_sound_not_to_the_end_of_the_sentence(web):
    async def go():
        rt, out = Runtime.create(), []

        async def send(m):
            out.append(m)
        e = rt.new_call(None)
        e.greet()
        s = StreamSession(e, Slow(), send, rt.ledger, tts_format=None if web else {"codec": "mulaw", "sample_rate": 8000})
        if web:
            s.piece_codec = "pcm24"
        await s.on_typed("1 saal ki FD par kitna byaaj milega")
        await s.wait()
        return out, [x["payload"]["first_audio_ms"] for x in rt.ledger.events() if x["event"] == "latency" and "first_audio_ms" in x["payload"]]
    out, waits = asyncio.run(go())
    audio = [m for m in out if m["type"] == "audio"]
    audio = [m for m in audio if m["tag"] == "reply"]
    assert audio and {m["codec"] for m in audio} == {"pcm24" if web else "mulaw"} and waits and waits[-1] < 350


def test_pieces_for_the_page_are_kept_as_a_file_that_plays():
    kept, kind = _to_keep(bytearray(b"\x01\x00" * 100 + b"\x01"), "pcm24")
    assert kind == "wav" and kept[:4] == b"RIFF" and _to_keep(bytearray(b"x"), "mulaw") == (b"x", "mulaw")


def test_an_agent_gets_the_desk_and_nothing_else(monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "long-password")
    monkeypatch.setenv("HAANJI_STAFF_PIN", "1111")
    monkeypatch.setenv("HAANJI_AGENT_PIN", "2222")
    monkeypatch.setattr(api, "_pin_wrong", [])
    c = TestClient(api.app)
    assert c.post("/api/staff/login", json={"token": "2222"}).json()["role"] == "agent"
    assert c.get("/api/desk/queue").status_code == 200 and c.get("/desk").status_code == 200
    assert c.get("/api/analytics").status_code == 401 and c.get("/api/history?everyone=true").status_code in (401, 403, 200)
    assert not c.get("/api/history?everyone=true").json().get("staff")
    assert c.get("/dashboard", follow_redirects=False).status_code == 303
    cookie = c.cookies[api.STAFF_COOKIE]
    c.cookies.clear()
    assert c.post("/api/staff/login", json={"token": "1111"}).json()["role"] == "supervisor"
    assert c.get("/api/analytics").status_code == 200
    monkeypatch.delenv("HAANJI_AGENT_PIN")                  # the role is switched off: its old cookies stop working
    c.cookies.clear()
    c.cookies.set(api.STAFF_COOKIE, cookie)
    assert c.get("/api/desk/queue").status_code == 401
