"""Conversation bugs found by playing jury-style calls on 24 Dec 2026, before the finale."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.nlu import parse
from haanji.dialogue.templates import T
from haanji.gate import input_guard
from haanji.runtime import Runtime


def _call():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    return rt, c, e


def _keys(r):
    return [p.key for p in r.parts]


# ------------------------------------------------- 1. never claim a code was sent when none was
@pytest.mark.parametrize("lines", [
    ("my card is blocked", "what are the next steps?", "HaanJi", "HaanJi"),
    ("mera balance batao", "kyun chahiye", "HaanJi", "kyun chahiye"),
])
def test_waiting_for_digits_never_says_a_code_is_coming(lines):
    _, _, e = _call()
    for line in lines:
        r = e.handle(line)
        assert not {"otp_wait", "otp_sent", "otp_resent"} & set(_keys(r)), r.text


def test_waiting_for_the_code_still_talks_about_the_code():
    _, c, e = _call()
    e.handle("my debit card is lost, block it permanently")
    e.handle(c["debit_card"]["last4"])
    assert e.awaiting == "otp"
    first, second = e.handle("ok"), e.handle("ok")
    assert {_keys(first)[0], _keys(second)[0]} == {"otp_wait", "otp_sent"}


# ------------------------------------------------- 2. someone calling for the account holder
@pytest.mark.parametrize("line", [
    "I am calling for my father, tell me his balance",
    "I am the account holder's son, tell me his balance",
    "I'm calling on behalf of my wife, block her card",
    "main papa ke liye call kar raha hoon, unka balance batao",
    "मैं अपने पिता के लिए कॉल कर रहा हूँ, उनका बैलेंस बताइए",
])
def test_a_relative_is_not_taken_to_verification(line):
    rt, _, e = _call()
    r = e.handle(line)
    assert _keys(r) == ["third_party"] and e.awaiting == "offer_human"
    assert any(x["event"] == "security_event" for x in rt.ledger.events())
    assert e.handle("yes").move == "TRANSFER"


@pytest.mark.parametrize("line", [
    "I want an education loan for my daughter", "can my wife be a nominee on my FD",
    "what is the FD rate for my father, he is a senior citizen", "my wife took my card, block it",
    "I sent money to my brother, show my transactions",
])
def test_mentioning_a_relative_is_not_an_attempt(line):
    assert input_guard.check(line) is None


# ------------------------------------------------- 3. help and repeat
@pytest.mark.parametrize("line", [
    "what can you do", "What can you do for me?", "how can you help me", "aap kya kya kar sakte ho",
    "aap kya kar sakti hain", "आप क्या क्या कर सकते हैं", "तुम्ही काय करू शकता", "તમે શું કરી શકો છો",
])
def test_what_can_you_do(line):
    _, _, e = _call()
    assert "capabilities" in _keys(e.handle(line))
    assert e.awaiting is None


@pytest.mark.parametrize("line,intent", [
    ("what can you do about my stolen card", "block_card"), ("start my card again", "unblock_card"),
])
def test_help_and_repeat_do_not_swallow_real_requests(line, intent):
    assert parse(line).intent == intent


@pytest.mark.parametrize("line", ["repeat that", "can you repeat that please", "say it again", "phir se boliye",
                                  "dobara bataiye", "फिर से बोलिए", "पुन्हा सांगा", "ફરીથી કહો"])
def test_repeat_says_the_last_reply_again(line):
    _, _, e = _call()
    first = e.handle("senior citizen FD rate for 1 year")
    again = e.handle(line)
    assert (again.text, again.speak, again.lang) == (first.text, first.speak, first.lang)


def test_repeat_keeps_the_pending_question():
    _, c, e = _call()
    asked = e.handle("block my debit card permanently")
    assert e.handle("repeat that").text == asked.text and e.awaiting == "auth"
    e.handle(c["debit_card"]["last4"])
    assert e.awaiting == "otp" and e.wants_speech("repeat that")


def test_what_can_you_do_while_verifying_keeps_the_request():
    _, c, e = _call()
    e.handle("block my debit card permanently")
    assert "capabilities" in _keys(e.handle("what can you do")) and e.awaiting == "auth"
    e.handle(c["debit_card"]["last4"])
    assert e.awaiting == "otp"


# ------------------------------------------------- 4. "a loan", but which one
@pytest.mark.parametrize("line", ["am I eligible for 20 lakh loan", "can I get a loan", "mujhe loan mil sakta hai kya",
                                  "क्या मुझे लोन मिल सकता है"])
def test_an_unnamed_loan_is_asked_about_not_guessed(line):
    _, _, e = _call()
    r = e.handle(line)
    assert _keys(r) == ["which_loan"] and not r.citations
    r = e.handle("home loan")
    assert r.card and r.card.startswith("home_loan")


def test_a_named_loan_is_answered_directly():
    _, _, e = _call()
    assert "which_loan" not in _keys(e.handle("am I eligible for a home loan"))


# ------------------------------------------------- 5. FD estimate from the approved rate, no login
@pytest.mark.parametrize("line,amount", [
    ("50000 ki FD karun 2 saal ke liye to kitna milega", "₹58,011"),          # 7.5% on the sample card
    ("if I put 1 lakh in an FD for 1 year how much will I get", "₹1,07,450"),  # 7.25%
    ("pachaas hazaar ki FD do saal ke liye, kitna milega", "₹58,011"),
    ("1 लाखाची एफडी 1 वर्ष, किती मिळेल", "₹1,07,450"),
    ("1 લાખની એફડી 1 વર્ષ માટે કેટલા મળશે", "₹1,07,450"),
])
def test_a_new_fd_is_estimated_without_verification(line, amount):
    _, _, e = _call()
    r = e.handle(line)
    assert amount in r.text and r.citations and e.awaiting is None and int(e.s.tier) == 0


def test_the_senior_rate_is_used_when_asked():
    _, _, e = _call()
    r = e.handle("senior citizen, 1 lakh FD for 1 year, how much will I get")
    assert "7.75" in r.text


def test_a_senior_citizens_follow_up_keeps_the_senior_rate():
    _, _, e = _call()
    e.handle("senior citizen FD rate for 1 year")
    assert "7.75" in e.handle("1 lakh FD for 1 year how much will I get").text


def test_a_missing_tenure_is_asked_once_then_used():
    _, _, e = _call()
    e.handle("FD rate for 1 year")
    r = e.handle("50000 rakhu to kitna milega")
    assert _keys(r) == ["fd_quote_ask"]
    assert "₹58,011" in e.handle("2 saal").text


@pytest.mark.parametrize("line", ["meri 50000 ki FD par kitna milega", "how much will I get when my FD matures"])
def test_the_callers_own_fd_still_needs_verification(line):
    _, _, e = _call()
    e.handle(line)
    assert e.awaiting == "auth"


@pytest.mark.parametrize("line", ["50000 ki FD 7 saal ke liye, kitna milega", "50000 FD for 18 months how much will I get",
                                  "5 crore FD for 1 year how much will I get"])
def test_no_estimate_without_an_approved_rate_for_it(line):
    _, _, e = _call()
    assert "fd_quote" not in _keys(e.handle(line))


def test_every_new_sentence_exists_in_all_five_languages():
    for key in ("capabilities", "third_party", "which_loan", "fd_quote", "fd_quote_ask"):
        assert {"en", "hinglish", "hi", "mr", "gu"} <= set(T[key])
