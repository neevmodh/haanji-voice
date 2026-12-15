"""#63: a final transcript that ends mid-thought waits briefly for the rest, so "mera card" + "credit wala" is one turn."""
import asyncio

import pytest

from haanji.voice import turns
from haanji.voice.turns import TurnModel, is_unfinished, load_smart_turn
from test_turns import make


@pytest.mark.parametrize("text", ["mera card", "mera card,", "block my", "balance aur", "मेरा कार्ड", "मेरा कार्ड और", "I want the",
                                  "card ka", "wo jo", "mera card...", "અને", "माझा"])
def test_unfinished(text):
    assert is_unfinished(text)


@pytest.mark.parametrize("text", ["mera balance batao", "block my card", "credit wala", "haan", "मेरा बैलेंस बताओ", "thank you", ""])
def test_finished(text):
    assert not is_unfinished(text)


def test_digits_are_held_only_while_digits_are_expected():
    assert is_unfinished("4 5 2", awaiting_digits=True) and not is_unfinished("4 5 2")
    assert not is_unfinished("4 5 2 1 9 8 7 6 5 4", awaiting_digits=True)


def run(coro):
    return asyncio.run(coro)


def test_two_finals_become_one_turn(monkeypatch):
    monkeypatch.setattr(turns, "HOLD_S", 0.05)
    rt, out, s = make()
    heard = []
    s._answer = lambda t, l=None: heard.append(t)

    async def go():
        s.on_final("mera card")
        assert heard == []                       # held, not answered
        await asyncio.sleep(0.01)
        s.on_final("credit wala")
        await asyncio.sleep(0.12)
    run(go())
    assert heard == ["mera card credit wala"]


def test_a_held_final_is_answered_alone_after_the_wait(monkeypatch):
    monkeypatch.setattr(turns, "HOLD_S", 0.03)
    rt, out, s = make()
    heard = []
    s._answer = lambda t, l=None: heard.append(t)

    async def go():
        s.on_final("balance aur")
        await asyncio.sleep(0.1)
    run(go())
    assert heard == ["balance aur"]


def test_a_finished_sentence_is_answered_at_once_and_hold_can_be_off():
    rt, out, s = make()
    heard = []
    s._answer = lambda t, l=None: heard.append(t)
    s.on_final("mera balance batao")
    assert heard == ["mera balance batao"]
    rt, out, s = make(hold=False)
    s._answer = lambda t, l=None: heard.append(t)
    s.on_final("mera card")
    assert heard[-1] == "mera card"


def test_the_hold_is_logged_and_no_filler_is_played(monkeypatch):
    monkeypatch.setattr(turns, "HOLD_S", 0.02)
    rt, out, s = make()

    async def go():
        s.on_final("mera card")
        await asyncio.sleep(0.01)
        assert not any(m.get("type") == "audio" for m in out)   # silence, not a "hmm", while holding
        await asyncio.sleep(0.1)
        await s.wait()
    run(go())
    assert any(e["event"] == "voice_metric" and e["payload"].get("name") == "turn_held" for e in rt.ledger.events())


def test_a_turn_model_can_hold_a_finished_looking_sentence():
    class Unsure(TurnModel):
        def incomplete_prob(self, pcm16, sample_rate):
            return 0.9
    rt, out, s = make(turn_model=Unsure())
    s.pcm = b"\0" * 3200
    assert s._hold_for("mera balance batao") == 1.0
    s.turn_model = type("Broken", (TurnModel,), {})()
    assert s._hold_for("mera balance batao") == 0.0          # a broken model never holds a caller up


def test_smart_turn_is_off_by_default_and_refuses_an_unchecked_model(monkeypatch, tmp_path):
    monkeypatch.delenv("HAANJI_SMART_TURN", raising=False)
    assert load_smart_turn() is None
    monkeypatch.setenv("HAANJI_SMART_TURN", "1")
    with pytest.raises(RuntimeError):
        load_smart_turn()                                    # no URL and checksum named
    (tmp_path / "smart_turn.onnx").write_bytes(b"not the model")
    monkeypatch.setenv("HAANJI_CACHE", str(tmp_path))
    monkeypatch.setenv("HAANJI_SMART_TURN_URL", "https://x.test/m.onnx")
    monkeypatch.setenv("HAANJI_SMART_TURN_SHA256", "0" * 64)
    with pytest.raises(RuntimeError, match="checksum"):
        load_smart_turn()
    assert not (tmp_path / "smart_turn.onnx").exists()


def test_caller_audio_is_kept_only_with_a_model_and_capped_at_eight_seconds():
    rt, out, s = make()
    s.feed(b"\1" * 1000)
    assert s.pcm == b""                                   # no turn model: nothing kept
    rt, out, s = make(turn_model=type("M", (TurnModel,), {"incomplete_prob": lambda self, p, r: 0.0})())
    s.feed(b"\1" * 300000)
    s.feed(b"\2" * 100000)
    assert len(s.pcm) == s.PCM_KEEP_BYTES and s.pcm.endswith(b"\2" * 100000)


def test_a_failing_smart_turn_load_means_no_model_not_a_failed_call(monkeypatch):
    import haanji.api as api
    api._turn_model_cache.clear()
    monkeypatch.setenv("HAANJI_SMART_TURN", "1")
    monkeypatch.delenv("HAANJI_SMART_TURN_URL", raising=False)
    assert api._turn_model() is None
    api._turn_model_cache.clear()
