"""The calculator: sums asked in one breath, the same sum with another figure, and what must stay a question about the account."""
import re

import pytest

from haanji.dialogue import sums
from haanji.runtime import Runtime


@pytest.fixture(scope="module")
def rt():
    return Runtime.create(":memory:")


def ask(rt, *said):
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    return [e.handle(t).text for t in said]


def emi(p, rate, months):
    r = rate / 1200
    return p * r * (1 + r) ** months / ((1 + r) ** months - 1)


def test_the_loan_an_emi_can_carry_never_costs_more_than_that_emi():
    for pay, rate, months in ((15000, 11, 60), (10000, 9.5, 48), (25000, 8.5, 240)):
        loan = float(sums.loan_for(pay, rate, months / 12))
        assert loan % 1000 == 0 and emi(loan, rate, months) <= pay < emi(loan + 1000, rate, months)


@pytest.mark.parametrize("said,figure", [
    ("Main har mahine 15000 de sakta hoon, 5 saal 11 percent par kitna loan milega?", "6,89,000"),
    ("मी दर महिन्याला 15000 भरू शकतो, 5 वर्षे 11 टक्के, किती कर्ज मिळेल?", "6,89,000"),
    ("મારે 15000 ની EMI પોસાય, 5 વર્ષ 11 ટકા, કેટલી લોન મળે?", "6,89,000"),
    ("5 lakh loan at 11 percent, EMI 10000, how many years?", "5 years 8 months"),
    ("5 lakh loan at 11% for 60 months", "10,871"),
    ("1 lakh par 7 percent 3 saal ka simple interest kitna hoga?", "21,000")])
def test_a_sum_asked_in_one_sentence(rt, said, figure):
    assert figure in ask(rt, said)[0]


def test_two_lengths_at_once_are_both_answered(rt):
    text = ask(rt, "5 lakh ka loan 11 percent 3 saal aur 5 saal dono ki EMI batao")[0]
    assert "16,369" in text and "10,871" in text


@pytest.mark.parametrize("first,then", [
    ("5 lakh loan 5 years 11 percent EMI?", "kya EMI kam ho sakti hai agar 7 saal karun?"),
    ("5 લાખની લોન 5 વર્ષ 11 ટકા, EMI કેટલી?", "7 વર્ષ હોય તો?"),
    ("5 लाख कर्ज 5 वर्षांसाठी 11 टक्के, EMI किती?", "7 वर्षे असेल तर?")])
def test_the_same_sum_with_another_length(rt, first, then):
    assert "8,561" in ask(rt, first, then)[1]


def test_a_misheard_line_does_not_forget_the_sum(rt):
    assert "16,369" in ask(rt, "5 lakh ka loan 5 saal 11 percent EMI kitni hogi?", "Agar pehla wala.", "Agar teen saal ho toh.")[2]


@pytest.mark.parametrize("said", ["mere loan ki EMI kitni hai?", "mera kitna loan baaki hai?", "what is my balance"])
def test_the_callers_own_loan_is_not_a_sum(rt, said):
    text = ask(rt, said)[0]
    assert sums.read(said) is None and not re.search(r"₹\d", text)
