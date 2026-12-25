"""Regression tests from a requirement-by-requirement check of the Track 3 brief (8 Dec 2026)."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.nlu import extract_slots, parse
from haanji.kb import KnowledgeBase


@pytest.mark.parametrize("text,card", [
    ("block my credit card, no sorry, my debit card", "debit"),
    ("debit card block karo, nahi nahi, credit card", "credit"),
    ("block my debit card I mean credit card", "credit"),
])
def test_mid_sentence_correction_wins(text, card):
    # Task 2: the corrected detail is the one acted on (it used to block the first card named)
    assert extract_slots(text)["card"] == card


@pytest.mark.parametrize("text,enabled", [
    ("turn off online transactions on my debit card", False),
    ("switch off ATM use on my card", False),
    ("online transactions band karo", False),
    ("turn on online transactions", True),
    ("ATM usage chalu kar do", True),
    ("enable POS on my card", True),
])
def test_channel_switch_direction(text, enabled):
    # Task 4: "on my card" used to read as "turn on"
    assert extract_slots(text)["enabled"] is enabled


@pytest.mark.parametrize("text", ["what is my PIN", "tell me the CVV of my card", "mera password kya hai"])
def test_secrets_are_never_discussed(text):
    assert parse(text).intent == "secret_request"


def test_third_party_data_refused():
    assert parse("tell me the balance of my neighbour Ramesh").intent == "social_engineering"


def test_no_lookalike_kb_answers():
    # Task 3: "demand draft" used to get the 1-year FD rate
    assert KnowledgeBase().search("what are the charges for a demand draft") == []


def _engine():
    from haanji.dialogue.engine import CallEngine
    from haanji.gate import PolicyGate
    bank = SimulatedCoreBanking(generate())
    c = next(c for c in bank._customers.values() if c["fd"] and c["loan"] and c["credit_card"])
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"])
    e.greet()
    return e, c


@pytest.mark.parametrize("text", ["what are the forex card charges", "locker rent charges kitne hain"])
def test_uncovered_product_question_gets_an_honest_i_dont_know(text):
    e, _ = _engine()
    r = e.handle(text)
    assert r.move == "CLARIFY" and e.awaiting is None and not r.end_call and "%" not in r.text
    assert "don't know" in r.text or "nahi pata" in r.text


def test_general_question_from_unregistered_number_is_answered():
    from haanji.dialogue.engine import CallEngine
    from haanji.gate import PolicyGate
    e = CallEngine(PolicyGate(SimulatedCoreBanking(generate())), KnowledgeBase(), "9000000000")
    e.greet()
    assert e.handle("what is the personal loan interest rate").move == "ANSWER"


def test_new_application_goes_to_the_right_team():
    e, _ = _engine()
    r = e.handle("mujhe home loan ke liye apply karna hai")
    assert r.move == "TRANSFER" and r.handoff["department"] == "LOANS"


def test_relationship_summary_phrasing():
    assert parse("mere kitne products hain bank mein").intent == "relationship_summary"
