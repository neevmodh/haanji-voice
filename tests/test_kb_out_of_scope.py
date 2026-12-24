"""Questions that used to pick a neighbouring card."""
import pytest

from haanji.kb import KnowledgeBase


@pytest.mark.parametrize("q", ["crypto mein invest kar sakta hoon", "can I invest in bitcoin", "क्रिप्टो में निवेश", "ક્રિપ્ટો રોકાણ"])
def test_crypto_has_no_card(q):
    assert KnowledgeBase().search(q) == []


@pytest.mark.parametrize("q,card", [("senior citizen fd rate 2 saal", "fd_rate_general_2y"), ("senior citizen fd rate for 3 years", "fd_rate_general_3y"),
                                    ("senior citizen fd rate", "fd_rate_senior_1y"), ("senior citizen fd rate 1 saal", "fd_rate_senior_1y")])
def test_a_senior_gets_the_tenure_they_asked_for(q, card):
    assert KnowledgeBase().search(q)[0].card["id"] == card
