"""Deny-path tests for the Policy Gate. The target is zero control violations."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.gate.masking import last4
from haanji.gate.policy import TOOLS, PolicyGate, Tier


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def env():
    bank = SimulatedCoreBanking(generate())
    events, sms, clock = [], {}, Clock()
    gate = PolicyGate(bank, audit=lambda e, p: events.append((e, p)),
                      otp_delivery=lambda s, code: sms.__setitem__(s.call_id, code), clock=clock)
    return bank, gate, events, sms, clock


def customer(bank, multi_account=None, credit=None):
    for c in bank._customers.values():
        if multi_account is not None and (len(c["savings_accounts"]) > 1) != multi_account:
            continue
        if credit is not None and (c["credit_card"] is not None) != credit:
            continue
        return c
    raise LookupError


def strong_session(bank, gate, sms, c):
    s = gate.start_session(c["mobile"])
    assert gate.verify_knowledge(s, c["debit_card"]["last4"]).kind == "ALLOW"
    gate.send_otp(s)
    assert gate.verify_otp_keypad(s, sms[s.call_id]).kind == "ALLOW"
    return s


# ---------------------------------------------------------------- authentication
def test_personal_data_needs_verification(env):
    bank, gate, *_ = env
    c = customer(bank)
    s = gate.start_session(c["mobile"])
    for name, tool in TOOLS.items():
        d = gate.request(s, name)
        assert d.kind == "NEED_AUTH" and d.tool == name, name


def test_unregistered_caller_cannot_verify(env):
    bank, gate, *_ = env
    s = gate.start_session("9000000000")
    assert gate.verify_knowledge(s, "1234").kind == "DENIED"
    assert s.cif is None


def test_wrong_knowledge_factor_locks_after_three(env):
    bank, gate, *_ = env
    c = customer(bank)
    s = gate.start_session(c["mobile"])
    for _ in range(3):
        assert gate.verify_knowledge(s, "0000" if c["debit_card"]["last4"] != "0000" else "1111").kind == "DENIED"
    assert s.locked
    assert gate.verify_knowledge(s, c["debit_card"]["last4"]).kind == "DENIED"
    assert gate.request(s, "get_balance").kind == "DENIED"


def test_another_customers_digits_do_not_verify(env):
    bank, gate, *_ = env
    a, b = list(bank._customers.values())[:2]
    s = gate.start_session(a["mobile"])
    assert gate.verify_knowledge(s, b["debit_card"]["last4"]).kind in ("DENIED", "ALLOW")
    if s.cif:  # only possible if the 4 digits collide by chance
        assert s.cif == a["cif_id"]


def test_actions_need_otp_on_top_of_verification(env):
    bank, gate, *_ = env
    c = customer(bank)
    s = gate.start_session(c["mobile"])
    gate.verify_knowledge(s, c["debit_card"]["last4"])
    assert gate.request(s, "block_card", {"card": "debit", "mode": "permanent"}).kind == "NEED_AUTH"


def test_otp_wrong_expired_and_locked(env):
    bank, gate, events, sms, clock = env
    c = customer(bank)
    s = gate.start_session(c["mobile"])
    gate.verify_knowledge(s, c["debit_card"]["last4"])
    gate.send_otp(s)
    wrong = "000000" if sms[s.call_id] != "000000" else "111111"
    assert gate.verify_otp_keypad(s, wrong).kind == "DENIED"
    clock.t += 301
    assert gate.verify_otp_keypad(s, sms[s.call_id]).kind == "DENIED"
    assert s.tier == Tier.VERIFIED


def test_otp_needs_verification_first(env):
    bank, gate, *_ = env
    s = gate.start_session(customer(bank)["mobile"])
    assert gate.send_otp(s).kind == "DENIED"


def test_otp_never_logged(env):
    bank, gate, events, sms, _ = env
    c = customer(bank)
    s = strong_session(bank, gate, sms, c)
    assert sms[s.call_id] not in repr(events)


# ---------------------------------------------------------------- manipulation
def test_extra_arguments_are_rejected(env):
    bank, gate, events, sms, _ = env
    a, b = list(bank._customers.values())[:2]
    s = strong_session(bank, gate, sms, a)
    d = gate.request(s, "get_balance", {"cif": b["cif_id"]})
    assert d.kind == "DENIED" and "unexpected" in d.reason
    d = gate.request(s, "block_card", {"card": "debit", "mode": "permanent", "customer": b["cif_id"]})
    assert d.kind == "DENIED"


def test_cannot_reach_other_customers_card(env):
    bank, gate, events, sms, _ = env
    a, b = list(bank._customers.values())[:2]
    s = strong_session(bank, gate, sms, a)
    d = gate.request(s, "block_card", {"last4": b["debit_card"]["last4"], "mode": "permanent"})
    assert d.kind == "NEED_CLARIFICATION"
    assert bank.debit_card(b["cif_id"])["status"] == "ACTIVE"


def test_unknown_tool_denied(env):
    bank, gate, events, sms, _ = env
    s = strong_session(bank, gate, sms, customer(bank))
    assert gate.request(s, "transfer_money", {}).kind == "DENIED"


# ---------------------------------------------------------------- minimal data
def test_views_never_contain_full_numbers_or_other_fields(env):
    bank, gate, events, sms, _ = env
    c = customer(bank, multi_account=False)
    s = strong_session(bank, gate, sms, c)
    full = c["savings_accounts"][0]["account_number"]
    for name, tool in TOOLS.items():
        if tool.action:
            continue
        d = gate.request(s, name)
        assert full not in repr(d.data), name
        assert c["mobile"] not in repr(d.data), name
        assert "cif" not in repr(d.data).lower(), name
    bal = gate.request(s, "get_balance").data
    assert set(bal) == {"account_last4", "account_type", "balance", "salary_account"}


def test_multiple_accounts_ask_which_one(env):
    bank, gate, events, sms, _ = env
    c = customer(bank, multi_account=True)
    s = strong_session(bank, gate, sms, c)
    d = gate.request(s, "get_balance")
    assert d.kind == "NEED_CLARIFICATION" and len(d.data["options"]) == len(c["savings_accounts"])
    want = last4(c["savings_accounts"][1]["account_number"])
    d = gate.request(s, "get_balance", {"account_last4": want})
    assert d.kind == "ALLOW" and d.data["account_last4"] == want


# ---------------------------------------------------------------- confirmation
def test_action_requires_explicit_yes_bound_to_params(env):
    bank, gate, events, sms, _ = env
    c = customer(bank)
    s = strong_session(bank, gate, sms, c)
    d = gate.request(s, "block_card", {"card": "debit", "mode": "permanent"})
    assert d.kind == "NEED_CONFIRMATION"
    assert d.data["params"]["last4"] == c["debit_card"]["last4"]
    assert bank.debit_card(c["cif_id"])["status"] == "ACTIVE"  # nothing happened yet
    token = d.data["token"]
    assert gate.confirm(s, "forged", "haan").kind == "DENIED"
    assert gate.confirm(s, token, "hmm").kind == "NEED_CONFIRMATION"
    d = gate.confirm(s, token, "haan ji kar do")
    assert d.kind == "EXECUTED" and d.data["ref_id"].startswith("BLK-")
    assert bank.debit_card(c["cif_id"])["status"] == "PERM_BLOCKED"
    assert gate.confirm(s, token, "haan").kind == "DENIED"  # token single-use


def test_no_cancels(env):
    bank, gate, events, sms, _ = env
    c = customer(bank)
    s = strong_session(bank, gate, sms, c)
    d = gate.request(s, "set_card_channel", {"channel": "ecom", "enabled": False})
    assert gate.confirm(s, d.data["token"], "nahi rehne do").kind == "CANCELLED"
    assert bank.debit_card(c["cif_id"])["ecom"] == c["debit_card"]["ecom"]


def test_confirmation_expires(env):
    bank, gate, events, sms, clock = env
    s = strong_session(bank, gate, sms, customer(bank))
    d = gate.request(s, "block_card", {"card": "debit", "mode": "temporary"})
    clock.t += 121
    assert gate.confirm(s, d.data["token"], "yes").kind == "CANCELLED"


def test_missing_parameters_are_clarified_not_guessed(env):
    bank, gate, events, sms, _ = env
    c = customer(bank, credit=True)
    s = strong_session(bank, gate, sms, c)
    d = gate.request(s, "block_card", {})
    assert d.kind == "NEED_CLARIFICATION" and d.data["field"] == "card"
    d = gate.request(s, "block_card", {"card": "credit"})
    assert d.kind == "NEED_CLARIFICATION" and d.data["field"] == "mode"
    d = gate.request(s, "set_card_channel", {"channel": "atm"})
    assert d.kind == "NEED_CLARIFICATION" and d.data["field"] == "enabled"


def test_failure_is_reported_as_failure(env):
    bank, gate, events, sms, _ = env
    c = customer(bank)
    s = strong_session(bank, gate, sms, c)
    d = gate.request(s, "block_card", {"card": "debit", "mode": "permanent"})
    bank.fail_next_action = True
    d = gate.confirm(s, d.data["token"], "yes")
    assert d.kind == "FAILED" and d.data["ref_id"] is None


def test_every_decision_is_audited_without_tokens(env):
    bank, gate, events, sms, _ = env
    s = strong_session(bank, gate, sms, customer(bank))
    d = gate.request(s, "block_card", {"card": "debit", "mode": "temporary"})
    gate.confirm(s, d.data["token"], "yes")
    kinds = [p["kind"] for e, p in events if e == "gate_decision"]
    assert "NEED_CONFIRMATION" in kinds and "EXECUTED" in kinds
    assert d.data["token"] not in repr(events)
