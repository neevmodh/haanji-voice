"""A real call, 27 Dec 2026: "seventy three thousand" became ₹3,000, and "can you speak fast?" got "I don't know that"."""
import pytest

from haanji.dialogue.engine import wants_slower
from haanji.dialogue.fd_quote import amount_in
from haanji.dialogue.nlu import tx_filters
from haanji.dialogue.playbooks import rate_in, years_in
from haanji.dialogue.speech import number_words
from haanji.lang.amounts import _GU, _MR, in_figures, only_number
from haanji.runtime import Runtime


@pytest.mark.parametrize("lang, scale", [("en", "thousand"), ("hinglish", "hazaar"), ("hi", "हज़ार"), ("mr", "हजार"), ("gu", "હજાર")])
def test_every_number_up_to_99_before_thousand(lang, scale):
    for n in range(1, 100):
        word = {"mr": _MR, "gu": _GU}[lang][n - 1] if lang in ("mr", "gu") else number_words(n, lang)
        assert amount_in(in_figures(f"{word} {scale}")) == n * 1000, word


@pytest.mark.parametrize("text, amount", [
    ("one lakh twenty five thousand", 125000), ("ek lakh 25 hazaar", 125000), ("two hundred and fifty thousand", 250000), ("forty five lakh", 4500000),
    ("sadhe paintalis lakh", 4550000), ("dedh lakh", 150000), ("73 thousand", 73000)])
def test_sums_of_more_than_one_word(text, amount):
    assert amount_in(in_figures(text)) == amount


@pytest.mark.parametrize("text", ["nine seven six three", "block kar do", "three two five seven", "my card", "do din", "one of them"])
def test_what_is_not_such_a_number_stays_as_it_was_said(text):
    assert in_figures(text) == text


def test_rates_years_and_payment_filters():
    t = in_figures("emi for twenty five lakh for twenty two years at eight point five percent")
    assert (amount_in(t), years_in(t), rate_in(t)) == (2500000, 22, 8.5)
    assert tx_filters("transactions above twenty five thousand")["min_amount"] == 25000
    assert only_number("Seventy three.") == 73 and only_number("the seventy three") is None


@pytest.mark.parametrize("text, slow", [
    ("Can you speak fast?", False), ("Okay, you can speak in medium or fast voice.", False), ("थोड़ा tez बोलिए।", False), ("Normal speed.", False), ("jaldi boliye", False),
    ("don't speak slowly", False), ("ઝડપથી બોલો", False), ("जलद बोला", False), ("Can you speak slowly?", True), ("you are speaking too fast", True), ("don't speak so fast", True),
    ("bahut tez bol rahi ho", True), ("block my card fast", None), ("what is my balance", None)])
def test_speed_requests(text, slow):
    assert wants_slower(text) is slow


def call(*texts):
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet("en")
    return e, [e.handle(t) for t in texts]


def test_the_call_that_went_wrong():
    e, r = call("Hello.", "Can you speak slowly?", "Can you speak fast?", "How much will be seventy three thousand become in two year FD?", "Seventy three.", "Thousand.")
    assert "slowly" in r[1].text and "normal speed" in r[2].text and e.slow is False
    assert r[3].text.startswith("₹73,000") and r[4].text == "73 thousand or 73 lakh?" and r[5].text.startswith("₹73,000")


def test_a_speed_request_repeats_an_answer_with_figures_and_a_pending_question():
    e, r = call("mera balance batao", "tez boliye")
    assert e.awaiting == "auth" and r[1].text == r[0].text


def test_a_caller_who_stops_after_i_want_to_know_is_asked_to_go_on():
    e, r = call("Actually I want to know.", "current balance")
    assert e.awaiting == "auth" and "catch" not in r[0].text
