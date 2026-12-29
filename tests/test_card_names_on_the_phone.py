"""A real phone call on 29 Dec 2026: "Zenith Plus" was heard as "Gelip Plus", and misheard sentences led to the four digits."""
import pytest

from haanji.dialogue.llm_nlu import Understanding
from haanji.dialogue.nlu import Parse
from haanji.kb.short import heard
from haanji.runtime import Runtime
from haanji.voice.sarvam import KEYTERMS


@pytest.fixture()
def e():
    rt = Runtime.create(":memory:")
    c = next(c for c in rt.bank._customers.values() if c.get("debit_card"))
    e = rt.new_call(c["mobile"])
    e.greet()
    return e


def test_the_listener_is_given_the_card_names_within_its_limits():
    assert {"Zenith Plus", "Altura Plus", "Vetta", "annual fee"} <= set(KEYTERMS)
    assert len(KEYTERMS) == len(set(KEYTERMS)) <= 50 and max(map(len, KEYTERMS)) <= 64


@pytest.mark.parametrize("said", ["Gelip Plus credit card ki annual fee kitni hai?", "Genis Plus card fee", "Jelit plus credit card"])
def test_a_misheard_zenith_is_zenith(said):
    assert "zenith" in heard(said).lower()


@pytest.mark.parametrize("said", ["Gold Plus credit card", "Silver Plus card", "Altura Plus credit card", "Rewards plus card", "salary plus bonus kitna hai", "Zara plus kuch batao"])
def test_other_names_are_left_alone(said):
    assert "zenith" not in heard(said).lower()


def test_a_cut_off_name_is_the_card_just_spoken_about(e):
    e.handle("Zenith Plus credit card ki annual fee kitni hai?")
    e.handle("Plus credit card ki annual fee kitni hai?")
    assert "zenith plus" in e._said.lower()


def test_a_card_question_with_emi_never_asks_for_the_digits(e):
    e.handle("Zenith Plus credit card ki annual fee kitni hai?")
    e.handle("Plus credit card ki EMI kitni hai, vo batao.")
    assert e.awaiting != "auth"
    e.handle("meri loan EMI kitni hai")
    assert e.awaiting == "auth"


class _Model:
    model, last_tokens = "m", 1

    def __init__(self, intent, sure):
        self.u = Understanding(Parse(intent, {}, sure, "hinglish"), sure)

    def understand(self, text, ctx):
        return self.u


@pytest.mark.parametrize("said,sure,asks", [("Credit karke account mein ki gayi hai.", 0.6, False), ("Credit karke account mein ki gayi hai.", 0.9, True),
                                            ("jeb mein kitna bacha hai", 0.6, True), ("abhi tak paise nahi aaye", 0.6, True)])
def test_a_weak_guess_at_a_statement_does_not_ask_for_the_digits(e, said, sure, asks):
    e._fallback = _Model("transactions", sure)
    e.handle(said)
    assert (e.awaiting == "auth") is asks
