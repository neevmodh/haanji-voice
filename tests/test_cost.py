"""`haanji cost`: the AI cost of a stored call, worked out by hand here."""
from haanji.ledger.cost import PRICES, by_call, report, summary


def _call(cid="CALL-1", said=100, seconds=60, voice=True, model=None):
    t = "2026-12-28T10:{:02d}:{:02d}+00:00"
    evs = [{"ts": t.format(0, 0), "event": "session_started", "payload": {}},
           {"ts": t.format(0, 5), "event": "turn", "payload": {"role": "agent", "text": "x" * said}}]
    if voice:
        evs.append({"ts": t.format(0, 6), "event": "latency", "payload": {}})
    if model:
        evs.append({"ts": t.format(0, 7), "event": "llm_turn", "payload": model})
    evs.append({"ts": t.format(seconds // 60, seconds % 60), "event": "call_closed", "payload": {}})
    return [{**e, "call_id": cid} for e in evs]


def test_one_minute_by_hand():
    luna = {"model": "gpt-6-luna", "tokens_in": 1000, "tokens_out": 100}
    r, = by_call(_call(said=200, model=luna))
    assert round(r["listening"], 4) == 0.49 and round(r["speaking"], 4) == round(0.2 * 0.04 * PRICES["usd_inr"], 4)
    assert round(r["models"], 6) == round((1000 * 0.2 + 100 * 1.0) / 1e6 * PRICES["usd_inr"], 6)
    assert not r["over"] and r["guessed"] == 0


def test_a_talkative_call_is_marked():
    rows = by_call(_call(said=900))
    assert rows[0]["over"] and summary(rows)["over_target"] == 1 and "CALL-1" in report(_call(said=900))


def test_a_call_with_more_words_than_time_is_a_test():
    assert by_call(_call(said=3000))[0]["test"] and report(_call(said=3000)).startswith("No voice call")


def test_typed_and_very_short_calls_are_left_out():
    assert by_call(_call(voice=False)) == [] == by_call(_call(seconds=10))
    assert report([]).startswith("No voice call")


def test_a_call_to_a_model_without_a_count_is_still_priced():
    r, = by_call(_call(model={"model": "sarvam-105b"}))
    assert r["models"] > 0 and r["guessed"] == 1
    dear, = by_call(_call(model={"model": "somebody-else"}))
    assert dear["models"] > r["models"]
