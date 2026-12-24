"""The caller lines of the 17 December phone calls (docs/real-calls.md), replayed as typed turns."""
from __future__ import annotations

import pytest

from haanji.dialogue.nlu import clearly_english
from haanji.kb import KnowledgeBase
from haanji.kb.store import _crores, _only_the_rate_differs
from haanji.runtime import Runtime
from haanji.voice.turns import is_hesitation

CALLS = {
    "digits": ["Mujhe apna savings account kholna hai, yahi bank mein.",
               "Senior citizen ko ek saal FD pe kitna interest milta hai?", "Haanji padega.", "My card is blocked.",
               "So what are the next steps?", "0000.", "HaanJi.", "Haanji.", "HaanJi.",
               "Actually I don't have number now.", "Actually I don't have number now, any other option?", "Yes.", "Yes."],
    "no_digits": ["Yes.", "My card is blocked.", "Actually I don't know my last four digits of my.", "Absolutely.",
                  "Yes, please."],
    "noise": ["Mera card khoh gaya, block karo.", "Tinn do panj satt.", "Tinn do panj saal.", "Kujh vi kaho.",
              "Ki Delhi se aise saaman paake nahi jaana chahiye.", "Us paudhe ke saamne hamara tamatar.",
              "Haan, phir uth lete hain.", "Ji kyon rupaye ka isko shayad."],
}


@pytest.fixture
def call():
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    return e


@pytest.mark.parametrize("name", CALLS)
def test_no_question_is_asked_more_than_twice_in_a_row(call, name):
    said = []
    for line in CALLS[name]:
        said.append(call.handle(line).text)
        if call.ended:
            break
    assert not any(a == b == c for a, b, c in zip(said, said[1:], said[2:]))
    assert call.offered_human                         # a caller who is stuck is offered a person


def test_background_talk_is_not_a_product_question(call):
    r = call.handle("Ki Delhi se aise saaman paake nahi jaana chahiye.")
    assert r.move == "CLARIFY" and not r.citations


@pytest.mark.parametrize("line", ["mera card block karo please", "please block my debit card"])
def test_a_new_request_is_not_a_yes_to_a_transfer(call, line):
    call.awaiting = "offer_human"
    r = call.handle(line)
    assert not call.ended and r.move == "VERIFY"


@pytest.mark.parametrize("line", ["yes", "haan ji", "yes please connect me", "haan, agent se baat karao"])
def test_a_real_yes_still_transfers(call, line):
    call.awaiting = "offer_human"
    assert call.handle(line).move == "TRANSFER"


def test_unclear_roman_words_do_not_switch_the_call_to_english(call):
    call.handle("Mera card khoh gaya, block karo.")
    assert call.handle("Kujh vi kaho.").lang == "hinglish"
    assert call.handle("What is this for?").lang == "en"
    assert clearly_english("block card now") and not clearly_english("kujh vi kaho")


@pytest.mark.parametrize("sound", ["hmm", "Uh.", "umm, hmm", "हम्म"])
def test_hesitation_is_not_a_request(call, sound):
    assert is_hesitation(sound) and not call.wants_speech(sound)


@pytest.mark.parametrize("words", ["haan", "ok", "aap", "a loan", "mera", "nahi", "ha", ""])
def test_words_are_not_hesitation(words):
    assert not is_hesitation(words)


@pytest.mark.parametrize("line", ["एफडीवर व्याजदर किती आहे?", "एफडीचा व्याजदर काय आहे?"])
def test_marathi_fd_rate(call, line):
    r = call.handle(line)
    assert r.lang == "mr" and r.card == "fd_rate_general_1y" and "टक्के" in r.text


def test_marathi_rate_sentence_is_used_with_other_rates():
    card = {"id": "fd_rate_general_1y", "tenure_months": 12, "value": 6.1}
    assert _only_the_rate_differs(card, "1 वर्षाच्या ठेवीवर {value} टक्के")
    assert not _only_the_rate_differs(card, "2 वर्षांच्या ठेवीवर {value} टक्के")       # another tenure
    assert not _only_the_rate_differs(card, "1 वर्ष, 7.25 टक्के")                      # a typed rate
    assert not _only_the_rate_differs({**card, "value": {"rate": 6}}, "1 वर्ष {rate}")
    assert not _only_the_rate_differs({"id": "gold_loan", "value": 6}, "{value} टक्के")


@pytest.mark.parametrize("text,lang,want", [
    ("up to ₹500 lakh", "en", "up to ₹5 crore"), ("₹500 lakh tak", "hinglish", "₹5 crore tak"),
    ("₹500 लाख तक", "hi", "₹5 करोड़ तक"), ("₹500 लाख", "mr", "₹5 कोटी"), ("₹500 લાખ", "gu", "₹5 કરોડ"),
    ("₹50 lakh", "en", "₹50 lakh"), ("₹150 lakh", "en", "₹150 lakh"), ("7.500 lakh", "en", "7.500 lakh")])
def test_whole_crores_are_said_as_crores(text, lang, want):
    assert _crores(text, lang) == want


def test_no_card_says_hundreds_of_lakhs():
    kb = KnowledgeBase()
    assert not any("00 lakh" in kb.render(c, "en") for c in kb.cards)
