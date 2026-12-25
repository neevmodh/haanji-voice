"""What went wrong on a real phone call on 25 December 2026, in the words the speech model heard."""
import pytest

from haanji.dialogue.llm_nlu import Understanding
from haanji.dialogue.nlu import Parse
from haanji.runtime import Runtime


@pytest.fixture
def call():
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if c["fd"] and c["loan"] and c["credit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    return e, c


@pytest.mark.parametrize("text", ["Who is the PM of India?", "PM of India kaun hai?", "भारत के प्रधानमंत्री कौन हैं?",
                                  "Aaj mausam kaisa hai?", "cricket match kaun jeeta"])
def test_a_question_outside_the_bank_gets_i_dont_know_and_the_call_goes_on(call, text):
    e, _ = call
    r = e.handle(text)
    assert [p.key for p in r.parts] == ["kb_unknown"] and not r.end_call and e.awaiting is None


def test_no_number_of_misses_moves_the_caller_to_a_person(call):
    e, _ = call
    replies = [e.handle(t) for t in ("asdf qwer", "blah blah blah", "zzz yyy", "qqq www", "PM kaun hai?")]
    assert all(r.move == "CLARIFY" and not r.end_call for r in replies) and not e.ended
    assert "agent" in replies[2].text.lower()            # after three, how to reach a person is said
    assert e.handle("Agent se baat karni hai").move == "TRANSFER"      # and asking for one still works


def test_a_sentence_cut_by_a_pause_is_joined_with_the_next_one(call):
    e, _ = call
    r = e.handle("Kya mujhe mera aakhri.")
    assert [p.key for p in r.parts] == ["go_on"] and not r.end_call
    e.handle("transaction batao")
    assert e.pending["intent"] == "transactions" and e.awaiting == "auth"


def test_digits_are_not_asked_again_after_every_sentence(call):
    e, c = call
    e.handle("Mera balance batao")
    e.handle("Senior citizen ko FD par kitna byaj milta hai?")
    for t in ("Haan.", "HaanJi.", "Yes."):
        assert not {"ask_verify", "verify_why", "verify_again"} & {p.key for p in e.handle(t).parts}
    assert e.handle(c["debit_card"]["last4"]).parts[0].key == "verify_ok"       # said late, they still count


def test_personal_details_still_need_the_digits(call):
    e, _ = call
    r = e.handle("Mera balance batao")
    assert r.move == "VERIFY" and "₹" not in r.text


def test_an_unsure_guess_at_all_accounts_does_not_ask_for_digits(call):
    e, _ = call

    class Model:
        model = "fake"

        def understand(self, text, ctx):
            return Understanding(Parse("relationship_summary", {}, 0.78, "hinglish"), 0.78)
    e._fallback = Model()
    assert e.handle("Abhi PM card hai ji ka.").move != "VERIFY"
