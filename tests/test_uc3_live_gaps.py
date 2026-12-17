"""Gaps found by playing the UC3 brief's journeys against the live demo (17 Dec 2026)."""
from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.runtime import Runtime


def _rt():
    return Runtime.create(bank=SimulatedCoreBanking(generate()))


def _multi_account_caller(rt, salary: bool):
    c = next(c for c in rt.bank._customers.values()
             if len(c["savings_accounts"]) > 1 and c["debit_card"]
             and not any(a.get("salary_account") for a in c["savings_accounts"]))
    if salary:                       # the synthetic bank flags no salary accounts: flag the second one
        c["savings_accounts"][1]["salary_account"] = True
    return c


def test_debit_card_digits_offered_for_verification_are_not_read_as_an_account():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"])
    e.greet()
    r = e.handle(f'mera debit card ka last 4 digit {c["debit_card"]["last4"]} hai, balance batao')
    assert int(e.s.tier) >= 1
    assert "khatam hone wala koi account nahi" not in r.text      # no "I don't see an account ending ..."
    assert e.awaiting == "clarify" and e.clarify["field"] == "account"


def test_account_digits_offered_for_verification_still_pick_that_account():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    acct = c["savings_accounts"][1]["account_number"][-4:]
    e = rt.new_call(c["mobile"])
    e.greet()
    r = e.handle(f"mere account ke last 4 digit {acct} hain, balance batao")
    assert int(e.s.tier) >= 1 and r.move == "ANSWER" and acct in r.text


def test_salary_choice_without_a_salary_account_is_explained_not_repeated():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("what is my balance")
    first = e.handle(c["debit_card"]["last4"])
    r = e.handle("the salary one")
    assert r.move == "CLARIFY" and e.awaiting == "clarify"
    assert "salary" in r.text.lower() and r.text != first.text
    r2 = e.handle("the first one")
    assert r2.move == "ANSWER"


def test_salary_choice_picks_the_salary_account_when_there_is_one():
    rt = _rt()
    c = _multi_account_caller(rt, salary=True)
    sal = next(a for a in c["savings_accounts"] if a.get("salary_account"))["account_number"][-4:]
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("what is my balance")
    e.handle(c["debit_card"]["last4"])
    r = e.handle("the salary one")
    assert r.move == "ANSWER" and sal in r.text


def test_channel_receipt_reads_as_a_proper_sentence():
    rt = _rt()
    c = next(c for c in rt.bank._customers.values() if c["debit_card"] and not c["credit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("turn off online payments on my debit card")
    e.handle(c["debit_card"]["last4"])
    e.keypad(rt.sms_outbox[e.s.call_id])
    r = e.handle("yes")
    assert r.move == "ACT" and "Done. online" not in r.text


def test_relationship_summary_uses_plain_plurals():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("give me a summary of all my accounts")
    r = e.handle(c["debit_card"]["last4"])
    assert "account(s)" not in r.text and f'{len(c["savings_accounts"])} savings accounts' in r.text


class _ModelSaysBalance:
    """Stands in for the language model: reads every unclear turn as a fresh balance request."""
    enabled = True

    def understand(self, text, ctx=None):
        from haanji.dialogue.llm_nlu import Understanding
        from haanji.dialogue.nlu import Parse
        return Understanding(Parse("balance", {}, 0.9), 0.9, False, None, "fake", 5.0)


def test_salary_choice_is_explained_with_the_model_fallback_on():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"], fallback=_ModelSaysBalance())
    e.greet()
    e.handle("what is my balance")
    e.handle(c["debit_card"]["last4"])
    r = e.handle("the salary one")
    assert r.move == "CLARIFY" and "salary" in r.text.lower()


def test_card_pause_before_and_during_verification():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("what is my balance")
    e.handle(c["debit_card"]["last4"])
    e.handle("the first one")
    pause = e.handle("Wait, don't block my card yet")
    assert "card_pause" in [part.key for part in pause.parts]
    assert e.s.call_id not in rt.sms_outbox
    e.handle("please block my debit card temporarily")
    assert e.awaiting == "otp"
    old_code = rt.sms_outbox[e.s.call_id]
    e.handle("रुकिए, किस कार्ड को ब्लॉक करेंगे?")
    assert e.pending is None and e.awaiting is None
    assert e.gate.verify_otp_keypad(e.s, old_code).kind == "DENIED"
    assert not e.actions


def test_identifying_account_never_guesses_a_benefit_plan():
    rt = _rt()
    c = _multi_account_caller(rt, salary=False)
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("What benefits come with my account?")
    e.handle(c["debit_card"]["last4"])
    answer = e.handle("the first one")
    assert not answer.card
    assert "variant_unknown" in [part.key for part in answer.parts]
