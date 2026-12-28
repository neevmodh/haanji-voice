"""28 Dec 2026, a real caller, after a list of all their products in English: "Can you repeat that balance slowly in Hindi?"
HaanJi gave one account's balance, in English. The answer just given is now said again, in the language asked for."""
import re

import pytest

from haanji.runtime import Runtime


@pytest.fixture
def call():
    def start(*turns):
        rt = Runtime.create()
        c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["loan"] and c["fd"] and c["debit_card"] and c["credit_card"])
        e = rt.new_call(c["mobile"])
        e.greet("en")
        for t in turns:
            r = e.handle(c["debit_card"]["last4"] if t == "#" else t)
        return e, r
    return start


def keys(r):
    return [p.key for p in r.parts if p.key not in ("verify_ok", "anything_else")]


def figures(r):
    return sorted(re.findall(r"\d[\d,.]*\d", r.text))


ALL = ("What all products do I have with the bank?", "#")
AGAIN = [("Can you repeat that balance slowly in Hindi?", "hi", True), ("repeat that in Hindi", "hi", False), ("Can you say that again slowly in Gujarati?", "gu", True),
         ("Hindi mein dobara boliye", "hi", False), ("please say it in Marathi", "mr", False), ("slowly in Hindi please", "hi", True), ("same thing in Hindi", "hi", False),
         ("Hindi mein batao", "hi", False), ("हिंदी में बताइए", "hi", False), ("આ જ ગુજરાતીમાં કહો", "gu", False), ("Can you repeat that slowly?", "en", True)]


@pytest.mark.parametrize("text,lang,slow", AGAIN)
@pytest.mark.parametrize("before", [ALL, ("what is my loan emi", "#"), ("what is the interest rate on a 1 year FD",), ("if I deposit 3 lakh for 2 years in FD how much will I get",)])
def test_the_same_answer_in_the_language_asked_for(call, before, text, lang, slow):
    e, first = call(*before)
    again = e.handle(text)
    assert again.lang == lang and e.slow is slow
    assert figures(again) == figures(first) and figures(first)
    assert keys(again) == keys(first)


def test_the_call_stays_in_that_language_and_comes_back(call):
    e, _ = call(*ALL)
    e.handle("Can you repeat that balance slowly in Hindi?")
    assert e.handle("mera loan ka EMI kitna hai").lang == "hi"
    assert e.handle("say that again in English").lang == "en"


def test_an_open_question_is_asked_again_and_stays_open(call):
    e, _ = call("block my debit card")
    r = e.handle("Can you repeat that in Hindi?")
    assert e.awaiting == "auth" and keys(r) == ["ask_verify"] and r.lang == "hi"


def test_a_card_is_never_blocked_by_saying_it_again(call):
    e, _ = call("block my debit card", "#")
    e.handle("say that again in Hindi")
    assert not e.s.executed if hasattr(e.s, "executed") else not e.actions


def test_nothing_private_is_said_again_before_the_check(call):
    e, _ = call("hello")
    assert "₹" not in e.handle("repeat my balance in Hindi").text and e.awaiting == "auth"


def test_another_question_is_answered_as_a_question(call):
    e, _ = call("what is my balance", "#")
    assert keys(e.handle("repeat my loan details in Hindi"))[0].startswith("loan")
    r = e.handle("what is my balance in English")
    assert keys(r) == ["balance"] and r.lang == "en"


@pytest.mark.parametrize("text", ["Speak in Hindi.", "Hindi mein baat karo", "marathi madhe bola"])
def test_only_changing_the_language_repeats_nothing(call, text):
    e, _ = call(*ALL)
    assert "₹" not in e.handle(text).text and e.lang == ("mr" if "marathi" in text else "hi")


def test_what_can_you_do_in_hindi(call):
    e, r = call("What can you help me with in Hindi?")
    assert r.lang == "hi" and e.turn_intent == "capabilities"


def test_a_yes_in_between_does_not_lose_the_answer(call):
    e, first = call(*ALL)
    e.handle("Yes.")
    assert figures(e.handle("Can you repeat that slowly in Hindi?")) == figures(first)
