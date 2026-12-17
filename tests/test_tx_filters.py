"""Transaction questions get the transactions they ask about, and summaries add up (AU spec, our words)."""
import re

import pytest

from haanji.dialogue.nlu import parse, tx_filters
from haanji.runtime import Runtime


@pytest.mark.parametrize("text,want", [
    ("has my salary been credited this month", {"kind": "salary", "direction": "C", "month": True}),
    ("list transactions over ₹5,000 in the last seven days", {"min_amount": 5000.0, "days": 7}),
    ("I paid ₹1,250 at a cafe last night, did it go through", {"amount": 1250.0, "days": 1, "direction": "D"}),
    ("around ₹2,000 got deducted yesterday", {"amount": 2000.0, "approx": True, "days": 1}),
    ("how much have I spent on UPI this week", {"kind": "upi", "direction": "D", "days": 7}),
    ("did any money come from Suresh today", {"payee": "Suresh", "direction": "C", "days": 0}),
    ("पिछले सात दिनों में ₹5,000 से ज्यादा के लेनदेन", {"min_amount": 5000.0, "days": 7}),
    ("refund aaya kya", {"kind": "refund", "direction": "C"}),
])
def test_filters_are_read_from_the_question(text, want):
    got = tx_filters(text)
    assert {k: got.get(k) for k in want} == want


def test_parse_carries_filters_for_transaction_requests():
    assert parse("show my transactions above ₹3,000").slots.get("min_amount") == 3000.0


def _call(pred=lambda c: True):
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and pred(c))
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("debit card status batao")
    e.handle(c["debit_card"]["last4"])
    return rt, e, c


def _amounts(text):
    return [float(a.replace(",", "")) for a in re.findall(r"₹([\d,]+(?:\.\d+)?)", text)]


def test_only_transactions_above_the_amount_are_read_out():
    rt, e, c = _call()
    r = e.handle("show me transactions above ₹500")
    listed = _amounts(r.text)
    assert r.move == "ANSWER" and listed and all(a >= 500 for a in listed)


def test_salary_question_answers_about_salary_or_says_none():
    rt, e, c = _call()
    r = e.handle("was my salary credited")
    assert "SALARY" in r.text.upper() or "don't see" in r.text


def test_a_name_is_not_something_the_records_hold():
    rt, e, c = _call()
    r = e.handle("did any money come from Suresh")
    assert "not who sent" in r.text


def test_upi_spend_gets_a_total():
    rt, e, c = _call()
    r = e.handle("how much did I spend on UPI")
    assert "don't see" in r.text or "UPI payments:" in r.text   # one payment, or a list with a total


def test_summary_adds_up_deposits_and_loans():
    rt, e, c = _call(lambda c: c.get("loan") and c.get("fd"))
    r = e.handle("tell me my total deposits and total loans separately")
    total = sum(a["balance"] for a in c["savings_accounts"]) + c["fd"]["fd_balance"]
    assert str(int(total)) in r.text.replace(",", "")
    assert str(int(c["loan"]["loan_balance"])) in r.text.replace(",", "")


def test_today_is_a_window_not_no_window():
    rt, e, c = _call()
    r = e.handle("did any money come in today")
    assert "today" in r.text and "since" not in r.text


def test_the_amount_filter_is_said_back():
    rt, e, c = _call()
    r = e.handle("show transactions above ₹900000 from the last 3 days")
    assert "above ₹9,00,000" in r.text


def test_summary_without_an_fd_does_not_mention_one():
    rt, e, c = _call(lambda c: not c.get("fd"))
    r = e.handle("give me a summary of everything I have")
    assert "fixed deposit together" not in r.text and "savings come to" in r.text


def test_latest_direction_correction_returns_one_matching_transaction():
    rt, e, c = _call()
    rows = rt.bank.transactions(c["cif_id"], c["savings_accounts"][0]["account_number"], n=None)
    debits = [row["amount"] for row in rows if row["type"] == "D"]
    assert len(debits) > 1
    for query in ("Show a credit transaction, sorry, the latest debit transaction",
                  "सिर्फ last debit transaction दिखाओ"):
        assert _amounts(e.handle(query).text) == debits[:1]


@pytest.mark.parametrize("field,question,part", [
    ("fd", "Will my fixed deposit renew automatically?", "renewal_unknown"),
    ("loan", "Why has my loan EMI increased?", "loan_detail_unknown"),
    ("credit_card", "What is my credit card minimum due?", "bill_detail_unknown"),
])
def test_summary_explains_missing_detail(field, question, part):
    _, e, _ = _call(lambda c: c[field])
    assert part in [p.key for p in e.handle(question).parts]
