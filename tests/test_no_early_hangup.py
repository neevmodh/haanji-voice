"""A real call was cut: "paanch minute ruko" was guessed as goodbye, then "last five transactions" was taken as a rating of five."""
import pytest

from haanji.dialogue.engine import rating_from
from haanji.dialogue.nlu import Parse
from haanji.runtime import Runtime


def call(fallback=None):
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"], fallback=fallback or (lambda t: None))
    e.greet()
    e.handle("Yes.")
    return rt, e


def ratings(rt):
    return [x for x in rt.ledger.events() if x["event"] == "csat"]


def test_the_call_that_was_cut():
    rt, e = call(lambda t: Parse("goodbye", {}, 0.8, "hinglish"))
    assert "line par hoon" in e.handle("Mujhe abhi paanch minute ruko.").text
    e.handle("I want to know my last five transactions.")
    assert not e.ended and e.awaiting == "auth" and not ratings(rt)


def test_a_guessed_goodbye_never_ends_the_call():
    rt, e = call(lambda t: Parse("goodbye", {}, 0.95, "hinglish"))
    e.handle("woh main baad mein dekhta")
    assert e.awaiting != "csat" and not e.ended


@pytest.mark.parametrize("text", ["I want to know my last five transactions.", "mera balance batao", "FD ka rate kya hai", "mera card block kar do",
                                  "paanch minute ruko"])
def test_a_request_at_the_rating_step_is_answered(text):
    rt, e = call()
    e.handle("bye")
    assert e.awaiting == "csat"
    e.handle(text)
    assert not e.ended and e.awaiting != "csat" and not ratings(rt)


@pytest.mark.parametrize("text,score", [
    ("five", 5), ("5", 5), ("paanch", 5), ("main paanch deta hoon", 5), ("I would give it four stars", 4), ("पाँच", 5), ("चार नंबर", 4), ("5 out of 5", 5),
    ("my last five transactions", None), ("paanch minute ruko", None), ("mujhe do lakh ka loan chahiye", None), ("two or three", None), ("bahut accha", None)])
def test_what_counts_as_a_rating(text, score):
    assert rating_from(text) == score


def test_a_real_goodbye_and_rating_still_close():
    rt, e = call()
    e.handle("bye")
    e.handle("four")
    assert e.ended and ratings(rt)[0]["payload"]["score"] == 4
