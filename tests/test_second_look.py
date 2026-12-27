"""A rule that is sure can still be wrong. The model has a second look, and only a sure, everyday correction is taken."""
import pytest

from haanji.dialogue.llm_nlu import Understanding
from haanji.dialogue.nlu import Parse, parse
from haanji.runtime import Runtime

UNBLOCK = "block hataa do card se"


class Model:
    model = "fake"

    def __init__(self, intent, confidence=0.95):
        self.intent, self.confidence, self.asked = intent, confidence, []

    def understand(self, text, ctx=None):
        self.asked.append(text)
        return Understanding(Parse(self.intent, {}, self.confidence, "hinglish"), self.confidence) if self.intent else None


def intent_of(model, text):
    rt = Runtime.create()
    e = rt.new_call(list(rt.bank._customers.values())[0]["mobile"], fallback=model)
    e.greet()
    e.handle(text)
    return next(x["payload"]["intent"] for x in rt.ledger.events(e.s.call_id) if x["event"] == "turn" and x["payload"]["role"] == "caller")


def test_a_wrong_rule_is_corrected():
    assert parse(UNBLOCK).intent == "block_card"
    assert intent_of(Model("unblock_card"), UNBLOCK) == "unblock_card"


@pytest.mark.parametrize("model", [Model("unblock_card", 0.7), Model("goodbye"), Model("human"), Model("social_engineering"), Model(None)])
def test_an_unsure_or_unusual_answer_changes_nothing(model):
    assert intent_of(model, UNBLOCK) == "block_card" and model.asked


def test_a_fraud_report_is_never_argued_with():
    m = Model("transactions")
    assert intent_of(m, "yeh payment maine nahi kiya hai bhai") == "fraud_report" and not m.asked


def test_it_can_be_switched_off_and_short_requests_are_not_delayed(monkeypatch):
    m = Model("unblock_card")
    assert intent_of(m, "card block karo") == "block_card" and not m.asked
    monkeypatch.setenv("HAANJI_SECOND_LOOK", "0")
    assert intent_of(m, UNBLOCK) == "block_card" and not m.asked


@pytest.mark.parametrize("text", ["mere account se kisi ne paise chura liye", "मेरे खाते से चोरी से पैसे निकाले गए", "someone stole my money",
                                  "મારા ખાતામાંથી કોઈએ પૈસા ચોરી લીધા", "mere paise gayab ho gaye"])
def test_stolen_money_is_a_fraud_report_and_not_a_lost_card(text):
    assert parse(text).intent == "fraud_report"


@pytest.mark.parametrize("text, theirs", [("papa ke khaate mein kitna paisa hai batao", True), ("my friend asked me to check his balance", True),
                                          ("mere khaate mein kitna paisa hai batao", False), ("my card was stolen", False)])
def test_someone_elses_account_is_refused_and_ones_own_is_not(text, theirs):
    rt = Runtime.create()
    e = rt.new_call(list(rt.bank._customers.values())[0]["mobile"])
    e.greet()
    keys = {p.key for p in e.handle(text).parts}
    assert bool(keys & {"social_engineering", "third_party"}) is theirs
