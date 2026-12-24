""" "Dheere boliye": the last reply again, slower. It is never a yes and changes nothing else."""
from __future__ import annotations

import pytest

from haanji.dialogue.engine import wants_slower
from haanji.runtime import Runtime
from haanji.voice.sarvam import slow_pace, voice_settings


@pytest.mark.parametrize("t", ["speak slowly please", "can you talk a bit slower", "slow down", "slower please", "you are speaking too fast",
                               "thoda dheere boliye", "dheere dheere bolo", "aap bahut tez bol rahe ho", "धीरे बोलिए", "थोड़ा धीरे बताइए",
                               "हळू बोला", "ધીમે બોલો"])
def test_heard_as_slower(t):
    assert wants_slower(t) is True


@pytest.mark.parametrize("t", ["normal speed", "thoda tez bolo", "speak faster please"])
def test_back_to_normal(t):
    assert wants_slower(t) is False


@pytest.mark.parametrize("t", ["block my card", "mera balance batao", "haan", "the app is slow", "my interest is growing slowly",
                               "speak to an agent", "tez loan chahiye", "fd rate kya hai", "speak slowly and block my debit card"])
def test_other_requests_are_left_alone(t):
    assert wants_slower(t) is None


def test_the_same_reply_again_and_the_question_stays_open():
    rt = Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("block my debit card")
    e.handle(c["debit_card"]["last4"])
    e.keypad(rt.sms_outbox[e.s.call_id])
    q = e.handle("temporary") if e.awaiting == "clarify" else None
    assert e.awaiting == "confirm"
    r = e.handle("dheere boliye")
    assert r.text == q.text and e.slow and e.awaiting == "confirm" and not e.actions
    e.handle("normal speed")
    assert not e.slow and e.awaiting == "confirm"
    assert e.handle("haan").move == "ACT"


def test_the_choice_survives_a_change_of_server():
    from haanji.state import dump, load
    rt = Runtime.create()
    e = rt.new_call(None)
    e.greet()
    e.handle("speak slowly")
    assert load(rt, dump(rt, e), e.s.call_id)[0].slow


def test_the_slow_pace_is_slower_in_every_language():
    assert all(slow_pace(x) < voice_settings(x)["pace"] for x in ("en", "hinglish", "hi", "mr", "gu"))
