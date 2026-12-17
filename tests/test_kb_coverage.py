"""Task 3: the knowledge base covers every category in the brief and can't state an unapproved number."""
import copy

import pytest

from haanji.dialogue.nlu import parse
from haanji.kb import KnowledgeBase
from haanji.kb.store import CATEGORIES, KBError, validate

KB = KnowledgeBase()


def test_every_brief_category_has_cards():
    have = {c["category"] for c in KB.cards}
    assert have == CATEGORIES


def test_every_card_has_a_source_and_three_languages():
    for c in KB.cards:
        assert c["source"]["doc"] and c["source"]["section"], c["id"]
        assert {"en", "hinglish", "hi", "mr", "gu"} <= set(c["say"]), c["id"]


def test_a_number_typed_into_the_wording_is_rejected():
    cards = copy.deepcopy(KB.cards)
    card = next(c for c in cards if c["id"] == "home_loan_rate")
    card["say"]["en"] = "Home loans start from 6.5 percent per year."
    with pytest.raises(KBError, match="not in the card's approved value"):
        validate(cards, "2026-04-23")


def test_a_card_without_a_source_is_rejected():
    cards = copy.deepcopy(KB.cards)
    cards[0]["source"] = {"doc": "Rates at a Glance"}
    with pytest.raises(KBError):
        validate(cards, "2026-04-23")


@pytest.mark.parametrize("q,card", [
    ("what is the savings account interest rate", "savings_interest_rate"),
    ("current account kholna hai", "current_account"),
    ("recurring deposit rate kya hai", "rd_rate"),
    ("can I break my fd early", "fd_premature"),
    ("home loan interest rate", "home_loan_rate"),
    ("होम लोन की ब्याज दर क्या है", "home_loan_rate"),
    ("gold loan milta hai kya", "gold_loan"),
    ("tell me about mutual funds", "mutual_funds"),
    ("स्वास्थ्य बीमा", "health_insurance"),
    ("3 in 1 account kya hai", "three_in_one"),
    ("which debit card will I get with value account", "debit_card_by_account"),
    ("PIN bhool gaya", "faq_pin_reset"),
    ("home loan eligibility", "home_loan_eligibility"),
])
def test_product_questions_are_answered_with_a_citation(q, card):
    from haanji.runtime import Runtime
    e = Runtime.create().new_call(None)
    e.greet()
    r = e.handle(q)
    assert r.move == "ANSWER" and r.citations and r.citations[0] == KB.citation(KB.by_id(card))


def test_short_alias_does_not_match_inside_a_word():
    # "rd" (recurring deposit) used to match inside "card"
    assert all(h.card["id"] != "rd_rate" for h in KB.search("what are the forex card charges"))


def test_regulated_products_carry_their_disclaimers():
    assert "market risks" in KB.render(KB.by_id("mutual_funds"), "en")
    assert "can't recommend a specific scheme" in KB.render(KB.by_id("mutual_funds"), "en")
    for cid in ("health_insurance", "life_insurance"):
        assert "subject matter of solicitation" in KB.render(KB.by_id(cid), "en")


def test_debit_card_mapping_matches_the_brief():
    text = KB.render(KB.by_id("debit_card_by_account"), "en")
    for pair in ("Digital gets RuPay Platinum", "Value gets Visa Gold", "BSBDA and Vikaas get RuPay Classic"):
        assert pair in text


def test_own_product_still_reaches_the_customer_record():
    assert parse("mera loan kitna baaki hai").intent == "loan_info"


def test_missing_value_in_a_translated_answer_fails_at_load_time():
    card = copy.deepcopy(KB.cards[0])
    card["say"]["hi"] = "शुल्क {missing_fee} है।"
    with pytest.raises(KBError, match="hi: invalid answer template"):
        validate([card], "2026-04-23")


@pytest.mark.parametrize("question", ["नए चालू खाता के बारे में बताएं", "bike loan ke baare mein bataiye"])
def test_general_information_does_not_require_a_customer_account(question):
    assert parse(question).intent == "kb_question"
    assert parse("mere loan ke baare mein bataiye").intent == "loan_info"
