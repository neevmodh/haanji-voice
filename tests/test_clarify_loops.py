from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.runtime import Runtime


def _to_mode_question():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if not c["credit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("mera card kho gaya block karo")
    e.handle(c["debit_card"]["last4"])
    r = e.keypad(rt.sms_outbox[e.s.call_id])
    assert r.move == "CLARIFY" and e.awaiting == "clarify"
    return e


def test_first_one_picks_the_first_spoken_option():
    e = _to_mode_question()
    r = e.handle("pehla wala")
    assert r.move == "CONFIRM" and "temporary" in r.text


def test_second_one_in_english():
    e = _to_mode_question()
    assert "permanent" in e.handle("the second one").text


def test_unclear_answers_do_not_loop_forever():
    e = _to_mode_question()
    assert e.handle("hmm").move == "CLARIFY"
    r = e.handle("umm what")
    assert e.awaiting == "offer_human" and r.move == "CLARIFY"
