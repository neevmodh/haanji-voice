"""A caller with two accounts points at one of them in a full sentence. Live, 29 Dec 2026: "mujhe pehle wale account ka
dekhna hai" gave the balance of the second account, chosen earlier in the call."""
import pytest

from haanji.dialogue.followups import named_account, only_which_account
from haanji.dialogue.speech import format_inr
from haanji.runtime import Runtime

FIRST = ["Aur pehle wale mein.", "Mujhe pehle wale account ka dekhna hai.", "Pehle wale account ka balance batao", "What about the first one?",
         "Show me the balance of my first account", "पहले वाले खाते में कितना है", "पहिल्या खात्यात किती आहेत", "pahilya khatyat kiti aahet",
         "પહેલા ખાતામાં કેટલા છે", "pehla khata ma ketla che"]
SECOND = ["doosre wale account ka balance batao", "What is the balance of my second account?", "दूसरे वाले खाते में कितना है", "दुसऱ्या खात्यात किती आहेत", "બીજા ખાતામાં કેટલા છે"]
NEITHER = ["pehle balance batao", "pehle mera balance batao", "pehla wala transaction kya tha", "doosra account kholna hai", "I want to open a second account",
           "pehle wala card block karo", "pehle account ka balance batao phir FD", "dono account ka balance", "the first of January",
           "pehle wala nahi, doosra wala", "first loan account ka balance"]


@pytest.fixture(scope="module")
def rt():
    return Runtime.create(":memory:")


@pytest.fixture(scope="module")
def two(rt):
    return next(c for c in rt.bank._customers.values() if c.get("debit_card") and len(c["savings_accounts"]) == 2)


def _on(rt, c, choice, ask="mera balance batao"):
    e = rt.new_call(c["mobile"])
    e.greet()
    for t in (ask, c["debit_card"]["last4"], choice):
        r = e.handle(t)
    return e, r


def _sums(c):
    return [format_inr(a["balance"]) for a in c["savings_accounts"]]


@pytest.mark.parametrize("said", FIRST)
def test_the_first_account_is_the_first_account(rt, two, said):
    first, second = _sums(two)
    e, r = _on(rt, two, "doosra wala")
    assert second in r.text
    r = e.handle(said)
    assert first in r.text and second not in r.text, (said, r.text)


@pytest.mark.parametrize("said", SECOND)
def test_the_second_account_is_the_second_account(rt, two, said):
    first, second = _sums(two)
    e, _ = _on(rt, two, "pehla wala")
    r = e.handle(said)
    assert second in r.text and first not in r.text, (said, r.text)


@pytest.mark.parametrize("said", NEITHER)
def test_other_uses_of_first_and_second_point_at_no_account(said):
    assert named_account(said) is None


def test_the_chosen_account_stays_for_the_next_question(rt, two):
    first, second = _sums(two)
    e, _ = _on(rt, two, "doosra wala")
    assert second in e.handle("balance phir se batao").text
    assert first in e.handle("Mujhe pehle wale account ka dekhna hai.").text
    assert first in e.handle("Us account ka balance check karna hai.").text


def test_the_second_said_again_is_still_the_second(rt, two):
    e, _ = _on(rt, two, "doosra wala")
    assert _sums(two)[1] in e.handle("What is the balance of my second account?").text


def test_transactions_follow_the_account_too(rt, two):
    e, _ = _on(rt, two, "doosra wala")
    e.handle("pehle wale account ke last transactions batao")
    assert e._account == e._own_accounts()[0]


def test_a_question_about_the_kind_of_account_is_not_a_balance(rt, two):
    e, _ = _on(rt, two, "doosra wala")
    assert _sums(two)[0] not in e.handle("pehle wale account ka interest rate kya hai").text


def test_nothing_is_opened_before_the_caller_is_checked(rt, two):
    e = rt.new_call(two["mobile"])
    e.greet()
    r = e.handle("Pehle wale account ka balance batao")
    assert e.awaiting == "auth" and not any(s in r.text for s in _sums(two))


@pytest.mark.parametrize("said", ["Mujhe doosre wale account ka dekhna hai.", "Mujhe doosre account ka balance dekhna hai", "मुझे दूसरे वाले खाते का देखना है", "मला दुसऱ्या खात्याचे बघायचे आहे"])
def test_my_second_account_is_not_somebody_elses(rt, two, said):
    first, second = _sums(two)
    e, _ = _on(rt, two, "pehla wala")
    r = e.handle(said)
    assert second in r.text and first not in r.text, (said, r.text)


@pytest.mark.parametrize("said", ["Mujhe doosre customer ke account ka balance batao", "Ramesh ke doosre wale account ka balance batao", "mere bhai ke account ka balance batao",
                                  "Mujhe kisi doosre ke account ka dekhna hai", "Mujhe doosre account ka dekhna hai jo mere bhai ka hai", "show me another customer's account balance"])
def test_somebody_elses_account_stays_closed(rt, two, said):
    e, _ = _on(rt, two, "pehla wala")
    r = e.handle(said)
    assert not any(s in r.text for s in _sums(two)), (said, r.text)


def test_the_exception_needs_a_checked_caller(rt, two):
    e = rt.new_call(two["mobile"])
    e.greet()
    assert not any(s in e.handle("Mujhe doosre wale account ka dekhna hai.").text for s in _sums(two))


def test_the_answer_check_is_left_out_only_when_nothing_else_is_asked():
    for said in FIRST + SECOND + ["Mujhe doosre wale account ka dekhna hai."]:
        assert only_which_account(said), said
    for said in ("pehle wale account ka balance kam kyun hua", "why is my first account balance low", "doosre wale account mein charge kyun laga", "mera balance batao"):
        assert not only_which_account(said), said
