"""Lounge visits on a credit card are not in the bank's files. A phone test on 29 December got the debit card's visits instead."""
from types import SimpleNamespace

import pytest

from haanji.kb.routes import NO_CARD, card_for, credit_card_lounge
from haanji.runtime import Runtime

ASKED = ["Does Zenith Plus give lounge access?", "Zenith Plus par lounge access milta hai?", "ज़ेनिथ प्लस पर लाउंज मिलता है क्या?",
         "Zenith Plus कार्डवर लाउंज मिळतो का?", "ઝેનિથ પ્લસ પર લાઉન્જ મળે છે?", "credit card par airport lounge milta hai kya"]


@pytest.mark.parametrize("said", ASKED)
def test_no_card_answers_it(said):
    assert card_for(said) == NO_CARD and credit_card_lounge(said)


@pytest.mark.parametrize("said", ["Kaun se account mein airport lounge milta hai?", "debit card par lounge milta hai kya", "which debit card gives airport lounge access",
                                  "lounge wala card kaunsa hai", "Royale debit card lounge", "Zenith Plus ki fee kitni hai", "credit card ka bill kitna hai"])
def test_the_neighbours_are_left_alone(said):
    assert card_for(said) != NO_CARD and not credit_card_lounge(said)


def test_the_fee_in_the_same_sentence_is_still_answered():
    assert card_for("Zenith Plus card fee and lounge").startswith("credit_card_fees")


@pytest.mark.parametrize("said", ASKED[:3])
def test_the_model_is_not_asked_to_pick_a_card(said):
    asked = []

    class Picker:
        enabled, model = True, "m"

        def select(self, text, cards, lang, **kw):
            asked.append(text)
            return SimpleNamespace(card_id="debit_card_lounge", confidence=0.99, outcome="selected", ms=1, reason="", model="m")

    rt = Runtime.create(":memory:")
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    e._selector = Picker()
    r = e.handle(said)
    assert not asked and r.card != "debit_card_lounge" and "Royale" not in r.text
