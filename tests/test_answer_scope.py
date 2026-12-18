"""Synthetic checks for reply scope, clarification, and guarded actions."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.bench_au import _verified_call
from haanji.dialogue.nlu import tx_filters
from haanji.runtime import Runtime


def caller(multiple=False):
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"] and c["credit_card"]
             and c["loan"] and c["fd"] and (len(c["savings_accounts"]) > 1) == multiple)
    return rt, c, _verified_call(rt, c)


def keys(reply):
    return [part.key for part in reply.parts]


@pytest.mark.parametrize("question,expected", [
    ("Enable online payments only within India", "scope_help"),
    ("Turn on online payments in India only", "scope_help"),
    ("Sirf Bharat mein online payments chalu karo", "scope_help"),
    ("भारत में ऑनलाइन भुगतान चालू करें", "scope_help"),
    ("Could I enable my temporarily blocked card again?", "unblock_info"),
    ("Would I be able to unblock my debit card?", "unblock_info"),
    ("Kya main card unblock kar sakti hoon?", "unblock_info"),
    ("क्या मैं कार्ड अनब्लॉक कर सकता हूँ?", "unblock_info"),
    ("Enable domestic online payments only", "scope_help"),
    ("Turn off online and ATM payments", "scope_help"),
    ("Disable contactless payments on my debit card", "channel_unsupported"),
    ("Can I enable my temporarily blocked card again?", "unblock_info"),
])
def test_incomplete_or_unsupported_action_is_never_queued(question, expected):
    rt, _, e = caller()
    assert expected in keys(e.handle(question))
    assert e.pending is None and not e.s.pending and e.s.call_id not in rt.sms_outbox
    assert e.handle("yes").move != "ACT"


def test_unknown_card_ending_stops_before_challenge():
    rt, c, e = caller()
    bad = next(f"{i:04}" for i in range(10) if f"{i:04}" != c["credit_card"]["last4"])
    assert "no_such_card" in keys(e.handle(f"block my credit card ending {bad}"))
    assert not e.pending and not e.s.pending and e.s.call_id not in rt.sms_outbox


def test_uncertain_channel_keeps_other_transaction_filters():
    assert tx_filters("₹850 debited yesterday through UPI or card") == {
        "amount": 850, "direction": "D", "days": 1,
    }
    assert tx_filters("आज ₹750 transfer किए, पैसे मिले क्या")["direction"] == "D"


def test_highest_balance_comes_from_owned_accounts():
    _, c, e = caller(multiple=True)
    r = e.handle("Which account holds the highest balance?")
    top = max(c["savings_accounts"], key=lambda a: a["balance"])
    assert "highest" in keys(r) and top["account_number"][-4:] in r.text


def test_deposit_total_does_not_read_debts():
    _, _, e = caller()
    assert keys(e.handle("Tell me my total deposits")) == ["summary_money", "anything_else"]


def test_generic_transfer_does_not_inherit_fixture_topic():
    _, _, e = caller()
    assert e.handle("Please connect me to an agent").handoff["department"] == "GRIEVANCE"


@pytest.mark.parametrize("question,expected", [
    ("Why is my spendable balance lower?", "available_gap"),
    ("Why is my balance available to spend lower?", "available_gap"),
    ("Mera spendable balance kam kyun hai?", "available_gap"),
    ("उपलब्ध बैलेंस कम क्यों है?", "available_gap"),
    ("Why is my available balance different?", "available_gap"),
    ("Which debit card is linked to my account?", "salary_link"),
    ("How much can I receive if I break my FD?", "early_quote"),
    ("My credit card outstanding, first the due date please", "due_first"),
    ("Is my old account inactive?", "activity_unknown"),
    ("How much should I pay on my credit card this month?", "bill_detail_unknown"),
    ("I was charged twice for a purchase", "duplicate_check"),
])
def test_answer_addresses_the_requested_detail(question, expected):
    _, _, e = caller()
    assert expected in keys(e.handle(question))


def test_duplicate_query_waits_for_details_before_reading_entries():
    _, _, e = caller()
    first = e.handle("I was charged twice for a purchase")
    assert first.move == "CLARIFY" and "tx_found" not in keys(first)
    second = e.handle("₹840 yesterday")
    assert "settlement" in keys(second)
    assert {"tx_none", "tx_found"} & set(keys(second))


def test_restricted_request_stays_blocked_after_strong_auth():
    rt, _, e = caller()
    e.handle("enable online payments")
    e.keypad(rt.sms_outbox[e.s.call_id])
    e.handle("no")
    reply = e.handle("disable online and contactless payments")
    assert "scope_help" in keys(reply)
    assert e.s.pending is None and not e.actions


def test_hindi_term_beats_generic_deposit_overview():
    rt, _, _ = caller()
    rt.kb.cards = [
        {"id": "general", "category": "deposits", "aliases": ["deposit options"]},
        {"id": "term", "category": "rates", "tenure_months": 36, "aliases": ["long duration"]},
    ]
    assert rt.kb.search("तीन साल के लिए deposit options बताइए")[0].card["id"] == "term"


@pytest.mark.parametrize("question,expected", [
    ("Enable online payments only within India", "scope_help"),
    ("Could I enable my temporarily blocked card again?", "unblock_info"),
])
def test_qualifiers_still_prevent_action_after_strong_auth(question, expected):
    rt, _, e = caller()
    e.handle("enable online payments")
    assert e.keypad(rt.sms_outbox.pop(e.s.call_id)).move == "CONFIRM"
    e.handle("no")
    assert expected in keys(e.handle(question))
    assert not e.pending and not e.s.pending and not e.actions
    assert e.s.call_id not in rt.sms_outbox


def test_unambiguous_unblock_command_still_requests_verification():
    rt, _, e = caller()
    assert e.handle("Please unblock my debit card").move == "VERIFY"
    assert e.awaiting == "otp" and e.s.call_id in rt.sms_outbox
    assert not e.actions
