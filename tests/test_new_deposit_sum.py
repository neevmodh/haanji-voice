"""A sum, a time and "how much": what a new deposit gives, never the deposit the caller already holds."""
import pytest

from haanji.bench import bench_kb
from haanji.dialogue import fd_quote
from haanji.runtime import Runtime

ASKED = ["तीन लाख रुपये का दो साल में कितना?", "teen lakh ka do saal mein kitna milega", "how much will 3 lakh become in 2 years",
         "तीन लाखाचे दोन वर्षांत किती होतील?", "ત્રણ લાખના બે વર્ષમાં કેટલા થાય?"]


@pytest.mark.parametrize("before", [None, "what is the fd rate", "meri FD ki details batao"])
@pytest.mark.parametrize("text", ASKED)
def test_the_sum_asked_about_is_the_one_answered(before, text):
    rt = Runtime.create(kb=bench_kb())
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet("en")
    if before:
        e.handle(before)
        e.awaiting = None
    r = e.handle(text)
    assert "3,00,000" in r.text and r.move == "ANSWER" and r.citations


@pytest.mark.parametrize("text", ["meri FD par do saal mein kitna milega", "teen lakh ka loan do saal ke liye kitna EMI", "mujhe 3 lakh chahiye 2 saal ke liye, kitna lagega",
                                  "pichle 2 saal mein 3 lakh mein se kitna kharch hua", "तीन लाख के लोन की दो साल में कितनी किस्त", "3 lakh ka bima 2 saal ka kitna"])
def test_money_held_borrowed_or_spent_is_no_new_deposit(text):
    assert not fd_quote.asked(text, False)


def test_the_same_words_after_a_loan_are_about_the_loan():
    assert not fd_quote.asked("3 lakh ka 2 saal mein kitna", False, about_loans=True)
