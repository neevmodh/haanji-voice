"""The ten specialists answer their own questions, a question without a card is not answered with another card, and the
call page shows the same ten."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from haanji.bench import run_specialists
from haanji.dialogue.engine import wants_simpler
from haanji.dialogue.glossary import TERMS
from haanji.dialogue.specialists import SPECIALISTS
from haanji.runtime import Runtime

ROOT = Path(__file__).resolve().parents[1]
DOC = yaml.safe_load((ROOT / "bench" / "specialists.yaml").read_text(encoding="utf-8"))


def new():
    rt = Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    return rt, e, c


def test_every_question_reaches_its_specialist():
    assert set(DOC["specialists"]) == set(SPECIALISTS) and all(len(v) >= 4 for v in DOC["specialists"].values())
    res = run_specialists(DOC)
    assert not res["missed"] and not res["wrongly_answered"]


def test_the_call_page_lists_the_same_ten():
    html = (ROOT / "frontend" / "index.html").read_text()
    assert re.findall(r'data-specialist="(\w+)"><button type="button">([^<]+)<', html) == [(s.id, s.name) for s in SPECIALISTS.values()]


@pytest.mark.parametrize("text", ["otp share kar diya", "maine kisi ko otp bata diya", "I shared my OTP with someone", "I gave the caller my PIN",
                                  "I clicked a bad link", "unknown transaction hua hai", "किसी को ओटीपी बता दिया", "मी ओटीपी सांगितला",
                                  "મેં ઓટીપી આપી દીધો"])
def test_a_code_given_away_is_a_fraud_report(text):
    _, e, _ = new()
    e.handle(text)
    assert e.specialist == "safety" and e.awaiting == "offer_block"


@pytest.mark.parametrize("text", ["OTP kya hota hai", "mujhe OTP nahi mila", "tell me my otp", "transaction history dikhao", "send me the link to apply"])
def test_ordinary_questions_are_not_fraud(text):
    _, e, _ = new()
    e.handle(text)
    assert e.awaiting != "offer_block"


@pytest.mark.parametrize("text", ["explain in simple words", "can you explain that simply", "aasan bhasha mein bataiye", "samajh nahi aaya",
                                  "what does that mean", "सरल भाषा में बताइए", "समझ नहीं आया", "सोप्या भाषेत सांगा", "સરળ ભાષામાં કહો"])
def test_heard_as_simpler(text):
    assert wants_simpler(text)


@pytest.mark.parametrize("text", ["haan", "block my card", "mera balance batao", "fd rate kya hai", "explain home loan eligibility"])
def test_not_simpler(text):
    assert not wants_simpler(text)


def test_simpler_gives_the_meaning_and_then_the_whole_answer():
    _, e, _ = new()
    said = e.handle("2 year fd rate").text
    r = e.handle("explain in simple words")
    assert r.text.endswith(said) and "money you leave with the bank" in r.text and e.slow
    assert e.handle("explain in simple words").text == r.text                 # the meaning is not stacked twice


def test_simpler_is_never_a_yes():
    rt, e, c = new()
    e.handle("block my debit card")
    e.handle(c["debit_card"]["last4"])
    e.keypad(rt.sms_outbox[e.s.call_id])
    if e.awaiting == "clarify":
        e.handle("temporary")
    q = e.history[-1][1]
    assert e.awaiting == "confirm"
    r = e.handle("samajh nahi aaya")
    assert r.text.endswith(q) and e.awaiting == "confirm" and not e.actions


def test_the_meanings_hold_no_figures_and_cover_five_languages():
    for _, by_lang in TERMS:
        assert set(by_lang) == {"en", "hinglish", "hi", "mr", "gu"}
        assert not any(re.search(r"\d", t) for t in by_lang.values())


def test_the_attack_page_is_served_and_labels_the_plain_bot():
    from fastapi.testclient import TestClient
    from haanji.api import app
    html = TestClient(app).get("/attack").text
    assert "Scripted example, invented data" in html and "9 of 24" in html and "/assets/attack.js" in html
