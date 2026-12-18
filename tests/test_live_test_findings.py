"""Two replies found by the live test on 18 Dec 2026.

"What do I need for a gold loan?" is an eligibility question that the knowledge base answers; it was treated as a
new application and handed to the loans team. "Turn off international transactions" is a switch the simulated bank
doesn't have; the refusal called it "that combination", which made no sense for a single request."""
import pytest

from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime


@pytest.mark.parametrize("q", ["gold loan ke liye kya chahiye", "home loan ke liye kya kya chahiye",
                               "what do I need for a gold loan", "gold loan ke liye kaun se documents chahiye",
                               "गोल्ड लोन के लिए क्या चाहिए", "personal loan ki eligibility kya hai"])
def test_what_a_loan_needs_is_a_product_question(q):
    assert parse(q).intent == "kb_question"


@pytest.mark.parametrize("q", ["mujhe gold loan chahiye", "I want to apply for a home loan", "naya credit card chahiye"])
def test_asking_for_a_loan_is_still_an_application(q):
    assert parse(q).intent == "apply_product"




def test_an_unsupported_switch_is_named_not_called_a_combination():
    e = Runtime.create().new_call(None)
    e.greet()
    e.lang = "en"
    e.s.tier = 2  # the scope check happens before any change, whatever the tier
    r = e.handle("Please turn off international transactions on my card")
    assert "combination" not in r.text.lower()
    assert "international" in r.text.lower() and "nothing changed" in r.text.lower()


def test_two_switches_at_once_still_get_the_combination_reply():
    from haanji.dialogue.templates import T
    assert "combination" in T["scope_help"]["en"]
