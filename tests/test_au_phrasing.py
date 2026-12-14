"""Phrasings from AU's Test Cases.docx that once went to the wrong place."""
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
