import pytest

from haanji.dialogue.speech import format_inr, number_words, spoken_amount, spoken_date, spoken_digits


@pytest.mark.parametrize("amount,expected", [
    (0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (250000, "₹2,50,000"), (1234567.5, "₹12,34,567.50"),
    (10000000, "₹1,00,00,000"), (-4500, "-₹4,500"),
])
def test_indian_grouping(amount, expected):
    assert format_inr(amount) == expected


def test_lakh_and_crore_words():
    assert number_words(250000, "en") == "two lakh fifty thousand"
    assert number_words(250000, "hinglish") == "do lakh pachaas hazaar"
    assert number_words(250000, "hi") == "दो लाख पचास हज़ार"
    assert number_words(12345678, "en") == "one crore twenty-three lakh forty-five thousand six hundred seventy-eight"
    assert number_words(105, "hinglish") == "ek sau paanch"


def test_spoken_amount_with_paise():
    assert spoken_amount(1500.5, "en") == "one thousand five hundred rupees and fifty paise"
    assert spoken_amount(8999, "hinglish") == "aath hazaar nau sau ninyaanave rupaye"


def test_digits_and_dates():
    assert spoken_digits("4521", "hinglish") == "chaar paanch do ek"
    assert spoken_digits("4521", "hi") == "चार पाँच दो एक"
    assert spoken_date("2027-03-14", "hi") == "14 मार्च 2027"
