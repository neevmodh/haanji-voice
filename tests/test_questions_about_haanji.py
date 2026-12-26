"""Questions a caller, or a judge, asks about HaanJi itself (found by asking the live sites on 26 December 2026)."""
import pytest

from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime


@pytest.fixture
def e():
    rt = Runtime.create(":memory:")
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    return e


@pytest.mark.parametrize("said,key", [
    ("OTP kyun maangte ho?", "why_verify"), ("why do you need my OTP", "why_verify"), ("aap last four digit kyun maangte ho", "why_verify"),
    ("ओटीपी क्यों चाहिए", "why_verify"), ("How do you keep my data safe?", "data_safe"), ("mera data safe hai kya", "data_safe"),
    ("Card block mat karna, sirf poochh raha hoon ki kaise hota hai", "how_block"), ("how does card blocking work", "how_block")])
def test_they_are_answered(e, said, key):
    r = e.handle(said)
    assert key in e._last_keys and r.move == "ANSWER" and e.awaiting is None and not e.actions


@pytest.mark.parametrize("said,key", [("OTP kyun maangte ho?", "why_verify"), ("mera data safe hai kya", "data_safe"), ("digits kyun chahiye", "why_verify")])
def test_asked_during_the_digit_check_the_check_goes_on(e, said, key):
    e.handle("mera balance batao")
    assert e.awaiting == "auth"
    e.handle(said)
    assert key in e._last_keys and e.awaiting == "auth"


@pytest.mark.parametrize("said", ["mera card kho gaya, block kaise hota hai", "mera card block karo", "card abhi block karna hai kaise hota hai"])
def test_a_lost_card_is_still_blocked_not_explained(e, said):
    e.handle(said)
    assert "how_block" not in e._last_keys and e.awaiting == "auth"


@pytest.mark.parametrize("said", ["otp nahi aaya", "mera OTP 123456 hai", "apna OTP bata do", "code dobara bhejo"])
def test_other_otp_sentences_keep_their_meaning(e, said):
    e.handle(said)
    assert "why_verify" not in e._last_keys


class OwnFd:
    """The model on the live backup site took it for the caller's own deposit, and digits were asked for."""
    model = "test"

    def understand(self, text, ctx=None):
        return "fd_info", {}, 0.95


def test_breaking_an_fd_is_a_product_question_and_asks_no_digits(e):
    e._fallback = OwnFd()
    p = e._ask_the_model("FD time se pehle tod sakte hain kya?", parse("FD time se pehle tod sakte hain kya?"))
    assert p.intent == "kb_question"
    assert e.handle("FD time se pehle tod sakte hain kya?").move != "VERIFY" and e.awaiting is None
