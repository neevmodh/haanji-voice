"""The caller gets the fact they asked for, not the whole card (from a real call on 25 December 2026)."""
import re

import pytest

from haanji.kb.short import _FACTS, _SAY, heard, own_fact, same_question, short

FEES = {"id": "credit_card_fees", "value": {"altura": "199", "altura_plus": "499", "vetta": "2,999", "zenith": "7,999", "zenith_plus": "4,999"}, "say": {"en": "all of them"}}


def says(card, q, lang="en"):
    one = short(card, q)
    return one and one["say"][lang].format(**card["value"])


@pytest.mark.parametrize("q", ["annual charges of the Genis Plus credit card", "Janit Plus credit card annual charges",
                               "Zenith Plus card ki fees kitni hai", "ज़ेनिथ प्लस कार्ड की फीस", "झेनिथ प्लस कार्डची फी"])
def test_one_card_named_means_one_fee(q):
    out = says(FEES, q)
    assert "4,999" in out and not re.search("199|499 |2,999|7,999", out.replace("4,999", ""))


def test_no_card_named_asks_which_one():
    assert says(FEES, "credit card annual charges").endswith("?")
    assert short(FEES, "tell me all credit card fees") is None


def test_only_for_that_card_repeats_the_question():
    again = same_question("I want to know about the credit card annual charges", "No no no, I want only for Genit Plus. I only want for Genit Plus credit card.")
    assert "4,999" in says(FEES, again)


@pytest.mark.parametrize("text", ["beta card block karo", "alter my card", "जनता के लिए", "Janet called me", "royal enfield loan"])
def test_ordinary_words_are_left_alone(text):
    assert heard(text) == text


@pytest.mark.parametrize("intent,text,want", [
    ("loan_info", "meri emi kitni hai", "loan_emi"), ("loan_info", "when is my emi due", "loan_due"),
    ("loan_info", "kitni emi baaki hai", "loan_left"), ("loan_info", "loan ki details batao", None),
    ("credit_card_info", "what is my credit card limit", "card_limit"), ("credit_card_info", "credit card bill kitna hai", "card_dues"),
    ("fd_info", "fd mein kitna balance hai", "fd_amount"), ("fd_info", "meri fd kab mature hogi", "fd_date"), ("fd_info", "tell me about my fd", None)])
def test_own_products_give_one_fact(intent, text, want):
    assert own_fact(intent, text) == want


def test_every_entry_speaks_five_languages_with_the_same_figures():
    for cards, need, no, shape, name, field in _FACTS:
        words = shape if isinstance(shape, tuple) else _SAY[shape]
        assert len(words) == 5 and (name is None or len(name) == 5)
        assert len({tuple(sorted(re.findall(r"\{\w+\}", w))) for w in words}) == 1
