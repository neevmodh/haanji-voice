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


@pytest.mark.parametrize("q,months", [("तीन साल की एफडी", 36), ("दो साल के लिए", 24), ("three years", 36), ("ek saal", 12)])
def test_spoken_number_words_give_a_tenure(q, months):
    # search folds long vowels (तीन -> तिन); the number words must be folded the same way
    from haanji.kb.store import _tenure_months
    assert _tenure_months(q) == months


def test_hindi_cannot_keep_a_balance_finds_zero_balance(kb):
    q = "मैं पहली बार bank account खोल रहा हूँ और monthly balance maintain नहीं कर सकता। मेरे लिए कौन सा account सही रहेगा?"
    assert kb.search(q)[0].card["id"] == "savings_zero_balance"


def test_what_documents_to_open_a_savings_account_finds_the_documents_card_not_the_variants_card():
    """Found by the audio benchmark: this English question was answered with the savings account variants."""
    from haanji.bench import bench_kb
    hits = bench_kb().search("What documents do I need to open a savings account?")
    assert hits[0].card["id"] == "account_opening_documents"


def test_specific_product_and_rate_beat_generic_loan_aliases():
    kb = KnowledgeBase()
    kb.cards = [
        {"id": "overview", "aliases": ["personal loan", "loan kaise milta hai", "पर्सनल लोन"]},
        {"id": "pricing", "aliases": ["personal loan byaj", "पर्सनल लोन ब्याज"]},
        {"id": "secured", "aliases": ["gold loan"]},
    ]
    assert kb.search("personal loan ka byaj bataiye")[0].card["id"] == "pricing"
    assert kb.search("पर्सनल लोन की ब्याज दर बताओ")[0].card["id"] == "pricing"
    assert kb.search("gold loan kaise milta hai")[0].card["id"] == "secured"
    assert not kb.search("education loan kaise milta hai")
    assert not kb.index_for("एजुकेशन लोन की ब्याज दर")
    assert [c["id"] for c in kb.index_for("gold loan charges")] == ["secured"]


def test_hindi_product_queries_do_not_request_authentication():
    from haanji.dialogue.nlu import parse

    assert parse("जीरो बैलेंस अकाउंट खोलना है").intent == "kb_question"
    assert parse("वॉलेट का शुल्क क्या होगा").intent == "kb_question"
