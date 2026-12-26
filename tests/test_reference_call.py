"""Behaviours taken from AU's reference calls: say the call is recorded, and close with a 1 to 5 rating."""
import re
import pytest

from haanji.runtime import Runtime


def _call():
    rt = Runtime.create()
    e = rt.new_call(None)
    return rt, e, e.greet()


def _scores(rt):
    return [ev["payload"]["score"] for ev in rt.ledger.events() if ev["event"] == "csat"]


def test_the_greeting_says_the_call_is_recorded_before_anything_is_asked():
    _, _, g = _call()
    assert "record" in g.text and "AI" in g.text and g.text.index("record") < g.text.index("Boliye")


@pytest.mark.parametrize("lang,word", [("en", "recorded"), ("hinglish", "record"), ("hi", "रिकॉर्ड"), ("mr", "रेकॉर्ड"),
                                        ("gu", "રેકોર્ડ")])
def test_the_recording_notice_is_in_every_greeting_before_the_question(lang, word):
    from haanji.dialogue.templates import say
    text = say("greeting", lang)
    question = re.split(r"[.।!]\s+", text)[-1]
    assert question.endswith("?") and word in text.removesuffix(question)   # not tacked on after "how can I help"


def test_goodbye_asks_for_a_rating_instead_of_hanging_up():
    rt, e, _ = _call()
    r = e.handle("bas itna hi, dhanyavaad")
    assert not e.ended and not r.end_call and "1" in r.text and "5" in r.text
    r = e.handle("4")
    assert e.ended and r.end_call and e.outcome == "resolved" and _scores(rt) == [4]


@pytest.mark.parametrize("said,score", [("paanch", 5), ("three", 3), ("दो", 2), ("five stars", 5), ("मैं दूँगा चार", 4)])
def test_a_spoken_rating_is_understood(said, score):
    rt, e, _ = _call()
    e.handle("thank you, bye")
    e.handle(said)
    assert _scores(rt) == [score]


def test_the_rating_can_be_pressed_on_the_keypad():
    rt, e, _ = _call()
    e.handle("bye")
    e.keypad("3")
    assert e.ended and _scores(rt) == [3]


def test_a_rating_outside_one_to_five_is_asked_again_once_then_skipped():
    rt, e, _ = _call()
    e.handle("bye")
    r = e.handle("nine")
    assert not e.ended and "1" in r.text
    e.handle("nine")
    assert e.ended and _scores(rt) == [] and e.outcome == "resolved"


def test_a_question_in_place_of_a_rating_never_ends_the_call():
    rt, e, _ = _call()
    e.handle("bye")
    e.handle("nine")
    e.handle("what is the weather")
    assert not e.ended and _scores(rt) == []


def test_hanging_up_during_the_rating_is_still_a_resolved_call():
    rt, e, _ = _call()
    e.handle("bye")
    e.hangup()
    assert e.outcome == "resolved" and _scores(rt) == []


def test_the_rating_event_holds_only_the_score():
    rt, e, _ = _call()
    e.handle("bye")
    e.handle("5")
    ev = next(ev for ev in rt.ledger.events() if ev["event"] == "csat")
    assert set(ev["payload"]) == {"call_id", "score"}


def test_the_api_takes_a_one_digit_rating_on_the_keypad():
    from fastapi.testclient import TestClient

    from haanji.api import app
    c = TestClient(app)
    call = c.post("/api/calls", json={}).json()
    cid = call["call_id"]
    h = {"x-haanji-state": call["state"]} if call.get("state") else {}
    r = c.post(f"/api/calls/{cid}/say", json={"text": "bye"}, headers=h).json()
    assert r["awaiting"] == "csat" and not r["ended"]
    h = {"x-haanji-state": r["state"]} if r.get("state") else h
    r = c.post(f"/api/calls/{cid}/keypad", json={"digits": "4"}, headers=h)
    assert r.status_code == 200 and r.json()["ended"]
