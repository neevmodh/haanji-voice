"""The voice that is picked is the voice that speaks, and the cost card names it and uses its price."""
import asyncio
import base64

import pytest

from haanji.ledger import cost, trace
from haanji.runtime import Runtime
from haanji.voice.elevenlabs import SpareVoice, VoiceChain
from haanji.voice.sarvam import SarvamError, TtsResult
from haanji.voice.stream import StreamSession


class V:
    enabled, tts_model, speaker = True, "m", "s"

    def __init__(self, name, fail=False):
        self.name, self.fail = name, fail

    def synthesize(self, text, lang, **kw):
        if self.fail:
            raise SarvamError("down")
        return TtsResult(base64.b64encode(b"x").decode(), "mp3", 1.0)


def _call(tts):
    async def go():
        rt = Runtime.create()
        e = rt.new_call(None)

        async def send(m):
            pass
        s = StreamSession(e, tts, send, rt.ledger)
        s.on_final("What is the interest rate on a one year fixed deposit?", "en-IN")
        await s.wait()
        return rt.ledger.events()
    return asyncio.run(go())


@pytest.mark.parametrize("first,spare,who", [
    (V("sarvam"), V("elevenlabs"), "sarvam"), (V("elevenlabs"), V("sarvam"), "elevenlabs"), (V("elevenlabs", True), V("sarvam"), "sarvam")])
def test_the_cost_names_and_prices_the_voice_that_spoke(first, spare, who):
    evs = _call(SpareVoice(first, spare))
    row, p = cost.shown(evs), cost.PRICES
    each = p["speaking_sarvam_inr_per_1k_chars"] if who == "sarvam" else p["speaking_usd_per_1k_chars"] * p["usd_inr"]
    assert row["voices"] == [who] and row["characters"] and row["speaking"] == round(row["characters"] / 1000 * each, 3)
    assert abs(sum(t["voice_inr"] for t in trace.build(evs)["turns"]) - row["speaking"]) < 0.01


def test_both_voices_and_old_calls():
    def said(who, n):
        return {"event": "voice_metric", "payload": {"name": "spoken_by", "voice": who, "value": n}}
    dear = cost.PRICES["speaking_usd_per_1k_chars"] * cost.PRICES["usd_inr"]
    assert cost._speech_price([], cost.PRICES) == (dear, [], 0)
    per, who, n = cost._speech_price([said("sarvam", 50), said("elevenlabs", 50)], cost.PRICES)
    assert who == ["elevenlabs", "sarvam"] and n == 100 and per == pytest.approx((dear + 2.0) / 2)


def test_a_turn_by_turn_answer_says_whose_voice_it_is():
    assert VoiceChain([V("sarvam"), V("elevenlabs")], [V("elevenlabs", True), V("sarvam")]).synthesize("x", "en").voice == "sarvam"


def test_the_picked_voice_goes_first(monkeypatch):
    import haanji.api as api
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("HAANJI_SPEAKER", "elevenlabs")
    for want, who in ((None, "elevenlabs"), ("sarvam", "sarvam"), ("elevenlabs", "elevenlabs"), ("<junk>", "elevenlabs")):
        assert api._with_spare(V("sarvam"), "CALL-1", want).name == who
    monkeypatch.setenv("HAANJI_SPEAKER", "")
    assert api._with_spare(V("sarvam"), "CALL-1", None).name == "sarvam"


def test_a_typed_call_counts_the_speech_made_for_it(monkeypatch):
    from fastapi.testclient import TestClient

    import haanji.api as api
    monkeypatch.setattr(api, "turn_voice", VoiceChain([V("sarvam"), V("elevenlabs")], [V("elevenlabs"), V("sarvam")]))
    c = TestClient(api.app)
    r = c.post("/api/calls", json={"customer_index": 0}).json()
    cid, own = r["call_id"], {"X-HaanJi-State": r["state"]}
    before = cost.shown(api.rt.ledger.events(cid))
    assert before["speaking"] == 0 and before["voices"] == []
    monkeypatch.setattr(api.CallTape, "said", lambda *a: pytest.fail("a typed call is not recorded"))
    assert c.post(f"/api/tts?lang=en&call={cid}&tape=false", json={"text": "x" * 100}, headers=own).status_code == 200
    row = cost.shown(api.rt.ledger.events(cid))
    assert row["voices"] == ["elevenlabs"] and row["speaking"] == pytest.approx(cost.PRICES["speaking_usd_per_1k_chars"] * cost.PRICES["usd_inr"] / 10, abs=0.001)
    assert row["listening"] == 0


def test_a_browser_checks_for_a_newer_script():
    from fastapi.testclient import TestClient

    from haanji.api import app
    assert TestClient(app).get("/static/app.js").headers["cache-control"] == "no-cache"
    r = TestClient(app).get("/call")
    assert r.headers.get("cache-control") in ("no-cache", "no-store")


def test_one_turn_mode_speaks_with_sarvam_and_a_dropped_live_call_keeps_its_voice(monkeypatch):
    import haanji.api as api
    from haanji.voice.sarvam import SarvamVoice

    class Sarvam(SarvamVoice):
        def synthesize(self, *a, **kw):
            return V("sarvam").synthesize("x", "en")
    chain = VoiceChain([Sarvam(api_key="k"), V("elevenlabs")], [V("elevenlabs"), Sarvam(api_key="k")])
    monkeypatch.setattr(api, "turn_voice", chain)
    monkeypatch.setattr(api, "_live_voice", {"CALL-ZARA": "elevenlabs"})
    assert chain.synthesize("x", "en", **api._turn_first("CALL-1")).voice == "sarvam"
    assert chain.synthesize("x", "en", **api._turn_first("CALL-ZARA")).voice == "elevenlabs"
    assert api.voice_status()["turn_voice"] == "sarvam"
    broke = VoiceChain([Sarvam(api_key="k")], [V("elevenlabs"), V("sarvam", True)])
    assert broke.synthesize("x", "en", first="sarvam").voice == "elevenlabs"
