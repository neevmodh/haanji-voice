"""HAANJI_NLU=ai: the model reads the longer sentences and picks the approved card; rules and the Policy Gate stay in charge."""
import time

import pytest

from haanji.bench import bench_kb
from haanji.dialogue.llm_nlu import Understanding
from haanji.dialogue.nlu import Parse
from haanji.kb.select import Selection
from haanji.runtime import Runtime


class Model:
    model = "fake"

    def __init__(self, intent, confidence=0.95, wait=0.0):
        self.intent, self.confidence, self.wait, self.asked = intent, confidence, wait, []

    def understand(self, text, ctx=None):
        self.asked.append(text)
        time.sleep(self.wait)
        return Understanding(Parse(self.intent, {}, self.confidence, "en"), self.confidence) if self.intent else None


class Picker:
    enabled, model = True, "fake"

    def __init__(self, card=None, wait=0.0, confidence=0.95):
        self.card, self.wait, self.confidence, self.asked = card, wait, confidence, []

    def select(self, question, cards, lang=None, before=""):
        self.asked.append((question, before))
        time.sleep(self.wait)
        return Selection(self.card, self.confidence, "", "fake", 1.0)


@pytest.fixture
def call(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "ai")

    def make(model, picker):
        rt = Runtime.create(kb=bench_kb())
        e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"], fallback=model)
        e._selector = picker
        e.greet("en")
        return e
    return make


def test_a_question_without_a_shared_word_gets_the_right_card_with_its_source(call):
    picker = Picker("gold_loan")
    r = call(Model("kb_question"), picker).handle("could I borrow against my jewellery please")
    assert r.card == "gold_loan" and r.citations and len(picker.asked) == 1      # asked once a turn, whoever needs the cards


def test_no_card_means_i_do_not_know(call):
    r = call(Model("kb_question"), Picker(None)).handle("do you lend money to buy a cow or two")
    assert not r.card and not r.citations


def test_both_models_are_asked_at_the_same_time(call):
    e, t = call(Model("kb_question", wait=0.3), Picker("gold_loan", wait=0.3)), time.perf_counter()
    e.handle("could I borrow against my jewellery please")
    assert time.perf_counter() - t < 0.55


def test_an_account_request_in_new_words_still_needs_the_four_digits(call):
    r = call(Model("balance"), Picker(None)).handle("how much have I got left with you")
    assert r.move == "VERIFY" and "₹" not in r.text


def test_a_short_plain_request_waits_for_no_model(call):
    m, p = Model("transactions"), Picker("gold_loan")
    assert call(m, p).handle("what is my balance").move == "VERIFY" and not m.asked and not p.asked


def test_a_fraud_report_is_never_talked_down(call):
    m = Model("kb_question", 1.0)
    e = call(m, Picker("gold_loan"))
    e.handle("someone took money from my account without my permission")
    assert e.intents[-1] == "fraud_report" and not m.asked


@pytest.mark.parametrize("model, picker", [(Model(None), Picker("no_such_card", confidence=0.1)), (Model("goodbye"), Picker(None)), (Model("human"), Picker(None))])
def test_a_silent_or_odd_model_never_ends_or_moves_a_call(call, model, picker):
    r = call(model, picker).handle("tell me the thing about that other matter")
    assert not r.end_call


def test_what_a_transfer_costs_is_no_fraud_report_and_marathi_is_marathi():
    from haanji.lang.registry import detect_indic
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.handle("NEFT ya RTGS karne par paisa katta hai kya")
    assert e.intents[-1] == "kb_question" and detect_indic("दागिने ठेवून कर्ज मिळेल का") == "mr"
    e.handle("NEFT karne par mere paise kat gaye maine nahi kiya")
    assert e.intents[-1] == "fraud_report"


def test_my_deposit_is_not_turned_into_a_general_question(call):
    e = call(Model("kb_question"), Picker("gold_loan"))
    e.handle("मेरी एफडी पर ब्याज दर क्या चल रही है")
    assert e.intents[-1] == "fd_info"


@pytest.mark.parametrize("text, told", [("and what would the interest be on that?", True), ("uska byaj kitna lagega mujhe batao na", True), ("what rate do you give on a new two year deposit", False)])
def test_a_question_that_points_back_is_picked_with_the_sentence_before(call, text, told):
    picker = Picker("gold_loan")
    e = call(Model("kb_question"), picker)
    e.handle("could I borrow against my jewellery please")
    e.handle(text)
    assert bool(picker.asked[-1][1]) is told and picker.asked[-1][0] == text
