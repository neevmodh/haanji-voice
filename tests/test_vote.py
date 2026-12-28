"""One model alone may not overrule a sure rule when a second hosted model is there to ask."""
import pytest

from haanji.dialogue.fallback import FallbackChain
from haanji.dialogue.llm_nlu import LlmUnderstanding, Understanding
from haanji.dialogue.nlu import Parse
from haanji.kb.select import CardSelector
from haanji.runtime import Runtime


class Says(LlmUnderstanding):
    def __init__(self, model, intent):
        self.model, self.intent, self.asked = model, intent, 0

    def understand(self, text, ctx=None):
        self.asked += 1
        return Understanding(Parse(self.intent, {}, 0.95, "en"), 0.95, model=self.model) if self.intent else None


def outvoted(*models):
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e._fallback = FallbackChain(list(models))
    u = models[0].understand("x")
    return e._outvoted("what is enabled on my card", None, u, {})


@pytest.mark.parametrize("second, stays", [("card_channel", False), ("debit_card_status", True), (None, True)])
def test_both_models_must_agree_to_overrule_a_rule(second, stays):
    assert outvoted(Says("a", "card_channel"), Says("b", second)) is stays


def test_with_one_model_nothing_changes():
    assert outvoted(Says("a", "card_channel")) is False


def test_the_second_model_may_pick_the_card(monkeypatch):
    for k, v in {"LLM_BASE_URL": "https://one.example", "LLM_MODEL": "one", "LLM2_BASE_URL": "https://two.example", "LLM2_MODEL": "two"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KB_SELECT_WITH", raising=False)
    assert (CardSelector().model, CardSelector().spare.model) == ("one", "two")
    monkeypatch.setenv("KB_SELECT_WITH", "LLM2")
    s = CardSelector()
    assert (s.model, s.spare.model, s.spare.spare) == ("two", "one", None)
