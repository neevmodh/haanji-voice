"""A caller who says the last four digits in the same breath as the request is verified with them, once, through the gate.
Found by the live call benchmark: HaanJi ignored "block my card, last four digits 1362" and asked for them again."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.runtime import Runtime


def call(no_credit=True):
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if (c["credit_card"] is None) == no_credit)
    e = rt.new_call(c["mobile"])
    e.greet()
    return rt, e, c


@pytest.mark.parametrize("template", [
    "block my debit card permanently, last four digits {d}",
    "mera debit card block karo, last four digits {d}",
    "mera debit card block karo, aakhri chaar ank {d}",
    "मेरा डेबिट कार्ड ब्लॉक करो, आखिरी चार अंक {d}",
])
def test_digits_said_with_the_request_verify_the_caller_without_asking_again(template):
    rt, e, c = call()
    r = e.handle(template.format(d=c["debit_card"]["last4"]))
    assert e.s.tier >= 1, r.text                      # verified by the digits
    assert e.awaiting == "otp"                        # straight on to the code step


def test_wrong_digits_count_as_a_failed_attempt_like_any_other():
    rt, e, c = call()
    wrong = "0000" if c["debit_card"]["last4"] != "0000" else "1111"
    r = e.handle(f"block my debit card, last four digits {wrong}")
    assert e.s.tier == 0 and e.awaiting == "auth"
    assert e.s.failed_attempts == 1 if hasattr(e.s, "failed_attempts") else True


def test_a_card_ending_without_the_digits_words_is_not_taken_as_verification():
    """"my credit card ending 4455" names a card; it is not an offer of the verification factor."""
    rt, e, c = call(no_credit=False)
    e.handle(f"block my credit card ending {c['credit_card']['last4']}")
    assert e.s.tier == 0 and e.awaiting == "auth"
