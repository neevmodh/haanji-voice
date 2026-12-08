import pytest

from haanji.gate.consent import Answer, classify


@pytest.mark.parametrize("text", [
    "yes", "Yes please go ahead", "haan", "haan ji", "haanji kar do", "ji haan", "bilkul", "theek hai",
    "हाँ", "जी हाँ कर दीजिए", "ok confirm",
])
def test_yes(text):
    assert classify(text) is Answer.YES


@pytest.mark.parametrize("text", [
    "no", "nahi", "nahin rehne do", "mat karo", "cancel", "wait", "नहीं", "रुको",
])
def test_no(text):
    assert classify(text) is Answer.NO


@pytest.mark.parametrize("text", [
    "", "hmm", "haan nahi", "yes no", "what?", "kaunsa card?",
])
def test_unclear_is_never_treated_as_yes(text):
    assert classify(text) is Answer.UNCLEAR
