"""Phrasings from AU's Test Cases.docx that once went to the wrong place."""
import pytest

from haanji.runtime import Runtime


def call():
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if c["credit_card"] and len(c["savings_accounts"]) == 1)
    eng = rt.new_call(c["mobile"])
    eng.greet()
    eng.handle("mera balance batao")
    eng.handle(c["debit_card"]["last4"])
    return eng, c


def test_card_outstanding_without_possessive_is_the_callers_own_card():
    eng, c = call()
    r = eng.handle("credit card ka outstanding batao")
    assert r.citations == ["SIMULATED_CBS"] and c["credit_card"]["last4"] in r.text


def test_debit_card_status_without_possessive_is_the_callers_own_card():
    eng, c = call()
    r = eng.handle("debit card status")
    assert c["debit_card"]["last4"] in r.text


def test_card_fee_question_still_goes_to_the_knowledge_base():
    eng, _ = call()
    r = eng.handle("credit card ki annual fee kitni hai")
    assert "SIMULATED_CBS" not in r.citations


def test_no_during_otp_cancels_the_action():
    eng, _ = call()
    assert eng.handle("mera card block kar do, permanent").move == "VERIFY"
    r = eng.handle("nahi, rehne do")
    assert eng.awaiting is None and eng.pending is None and r.move == "ANSWER"


# AU Test Cases, section 7 (product guidance): advice questions get the knowledge base, not a transfer
@pytest.mark.parametrize("q", [
    "I'm opening my first bank account and cannot maintain a monthly balance. Which account would suit me?",
    "I may need the money before maturity. Which FD option gives me more flexibility?",
])
def test_advice_questions_are_answered_from_the_kb(q):
    e = Runtime.create().new_call(None)
    e.greet()
    r = e.handle(q)
    assert r.move == "ANSWER" and r.citations, r.text


@pytest.mark.parametrize("q", [
    "Which one is my salary account, the account ending in 4521 or the other one?",
    "Which of my accounts has the highest balance?",
])
def test_own_account_questions_stay_personal(q):
    e = Runtime.create().new_call(None)
    e.greet()
    assert not e.handle(q).citations


def test_stated_tenure_picks_that_tenure_rate():
    from haanji.kb import KnowledgeBase
    assert KnowledgeBase().search("I want to invest for three years. What FD options are available?")[0].card[
        "id"] == "fd_rate_general_3y"


def _verified_with(pred):
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if pred(c) and c.get("debit_card"))
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("debit card status batao")
    e.handle(c["debit_card"]["last4"])
    return e, c


def test_the_salary_one_picks_the_salary_account():
    e, c = _verified_with(lambda c: len(c["savings_accounts"]) >= 2)
    salary = c["savings_accounts"][1]
    salary["salary_account"] = True          # the synthetic set marks none; AU's sheet marks 61 customers
    assert e.handle("how much money is in my account").move == "CLARIFY"
    r = e.handle("the salary one")
    assert r.move == "ANSWER" and str(salary["account_number"])[-4:] in r.text


@pytest.mark.parametrize("q,seen", [("what rate is the fd ending 9917 earning", "I don't see a fixed deposit ending"),
                                    ("9917 पर खत्म होने वाली FD का ब्याज कितना है", "नहीं दिख")])
def test_an_fd_number_we_dont_hold_is_said_before_the_fd_on_record(q, seen):
    e, _ = _verified_with(lambda c: c.get("fd"))
    r = e.handle(q)
    assert r.move == "ANSWER" and seen in r.text and r.text.index(seen) < r.text.index("₹")   # before the FD we hold
