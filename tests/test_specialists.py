"""Ten specialists, one voice: every request and card has one owner, and nobody can use another's actions."""
from __future__ import annotations

import pytest

from haanji.dialogue import specialists
from haanji.dialogue.engine import INTENT_TOOL
from haanji.dialogue.specialists import SPECIALISTS, for_card, for_intent
from haanji.gate.policy import LEAD_PRODUCTS, TOOLS
from haanji.runtime import Runtime


@pytest.fixture
def call():
    rt = Runtime.create()
    c = next(x for x in rt.bank._customers.values() if x["debit_card"] and x["loan"])
    e = rt.new_call(c["mobile"])
    e.greet()
    return rt, e, c


def events(rt, e, name):
    return [x["payload"] for x in rt.ledger.events(e.s.call_id) if x["event"] == name]


def test_there_are_ten_and_every_owner_is_unique():
    assert len(SPECIALISTS) == 10
    owned = [i for s in SPECIALISTS.values() for i in s.intents]
    assert len(owned) == len(set(owned)) and set(INTENT_TOOL) <= set(owned)
    actions = [a for s in SPECIALISTS.values() for a in s.actions]
    assert sorted(a for a in actions if a != "create_lead") == sorted(
        t.name for t in TOOLS.values() if t.action and t.name in INTENT_TOOL.values())
    assert {s.id for s in SPECIALISTS.values() if "create_lead" in s.actions} == set(LEAD_PRODUCTS)


def test_each_action_belongs_to_the_specialist_of_its_request():
    for intent, tool in INTENT_TOOL.items():
        if TOOLS[tool].action:
            assert tool in SPECIALISTS[for_intent(intent)].actions


def test_every_knowledge_card_has_an_owner():
    for card in Runtime.create().kb.cards:
        assert for_card(card) in SPECIALISTS, card["id"]
    assert for_card({"id": "zzz", "category": "cards"}) is None


def test_the_specialist_changes_with_the_topic_and_is_audited(call):
    rt, e, _ = call
    e.handle("What is the FD rate for one year?")
    assert e.specialist == "deposits"
    e.handle("thanks")
    assert e.specialist == "deposits"                    # small talk changes nothing
    e.handle("home loan interest rate")
    assert e.specialist == "home_loan"
    e.handle("block my debit card")
    assert e.specialist == "safety"
    seen = events(rt, e, "specialist")
    assert [(x["from"], x["to"]) for x in seen] == [(None, "deposits"), ("deposits", "home_loan"), ("home_loan", "safety")]


def test_verification_is_kept_when_the_topic_changes(call):
    _, e, c = call
    e.handle("what is my loan emi")
    e.handle(c["debit_card"]["last4"])
    assert e.specialist == "loans" and int(e.s.tier) == 1
    assert e.handle("debit card status").move == "ANSWER" and e.specialist == "debit_card"


@pytest.mark.parametrize("sid", list(SPECIALISTS))
@pytest.mark.parametrize("tool,args", [("block_card", {"card": "debit", "mode": "temporary"}), ("unblock_card", {"card": "debit"}),
                                       ("set_card_channel", {"channel": "atm", "enabled": False})])
def test_the_gate_refuses_another_specialists_action(call, sid, tool, args):
    rt, e, c = call
    e.gate.verify_knowledge(e.s, c["debit_card"]["last4"])
    e.gate.send_otp(e.s)
    e.gate.verify_otp_keypad(e.s, rt.sms_outbox[e.s.call_id])
    e._specialise(sid)
    d = e.gate.request(e.s, tool, args)
    if tool in SPECIALISTS[sid].actions:
        assert d.kind == "NEED_CONFIRMATION"
    else:
        assert d.kind == "DENIED" and "specialist" in d.reason and e.s.pending is None


def test_a_pending_action_is_dropped_with_its_specialist(call):
    """A read-back from one specialist cannot be confirmed after the call moved to another."""
    rt, e, c = call
    e.gate.verify_knowledge(e.s, c["debit_card"]["last4"])
    e.gate.send_otp(e.s)
    e.gate.verify_otp_keypad(e.s, rt.sms_outbox[e.s.call_id])
    e._specialise("safety")
    token = e.gate.request(e.s, "block_card", {"card": "debit", "mode": "temporary"}).data["token"]
    e._specialise("deposits")
    assert e.gate.confirm(e.s, token, "yes").kind == "DENIED"
    assert rt.bank.customer(c["cif_id"])["debit_card"]["status"] == c["debit_card"]["status"]


def test_the_transfer_names_the_specialist(call):
    rt, e, _ = call
    e.handle("home loan interest rate")
    r = e.handle("agent please")
    assert r.handoff["specialist"] == "Home and property loans" and "Home and property loans" in r.handoff["summary"]


def test_a_saved_call_keeps_its_specialist(call):
    from haanji.state import dump, load
    rt, e, _ = call
    e.handle("home loan interest rate")
    again, _ = load(rt, dump(rt, e), e.s.call_id)
    assert again.specialist == "home_loan" and again.s.scope == specialists.SPECIALISTS["home_loan"].actions
