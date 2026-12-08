import pytest

from haanji.kb import KnowledgeBase


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase()


@pytest.mark.parametrize("query,card_id", [
    ("senior citizen ke liye FD rate kya hai ek saal ka", "fd_rate_senior_1y"),
    ("what is the fd interest rate for 1 year", "fd_rate_general_1y"),
    ("2 saal ka fd rate", "fd_rate_general_2y"),
    ("zero balance account kaise khole", "savings_zero_balance"),
    ("account kholne ke liye kya documents chahiye", "account_opening_documents"),
    ("kaunse card mein lounge access milta hai", "debit_card_lounge"),
    ("एफडी ब्याज कितना है", "fd_rate_general_1y"),
    ("persnal lon chahiye", "personal_loan_basics"),
])
def test_finds_the_right_card(kb, query, card_id):
    hits = kb.search(query)
    assert hits and hits[0].card["id"] == card_id


def test_unknown_question_returns_nothing(kb):
    assert kb.search("crypto wallet ki fees kitni hai") == []
    assert kb.search("aaj mausam kaisa hai") == []


def test_answers_only_use_card_values(kb):
    card = kb.by_id("fd_rate_senior_1y")
    for lang in ("en", "hinglish", "hi"):
        assert str(card["value"]) in kb.render(card, lang)
    assert "Rates at a Glance" in kb.citation(card)


def test_recommendations(kb):
    assert [c["id"] for c in kb.recommend("lounge")] == ["debit_card_lounge"]
