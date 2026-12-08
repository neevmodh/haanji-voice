import pytest

from haanji.dialogue.concepts import concepts_in, infer
from haanji.dialogue.nlu import parse


@pytest.mark.parametrize("text,intent", [
    ("someone stole my wallet with my card in it", "block_card"),
    ("card blok kar do jaldi", "block_card"),
    ("whats my ballance", "balance"),
    ("mere account se paise nikal gaye maine kuch nahi kiya", "fraud_report"),
    ("મારા ખાતામાંથી પૈસા કપાઈ ગયા, મેં કંઈ કર્યું નથી", "fraud_report"),
    ("kisi sahab se baat karwa dijiye please", "human"),
])
def test_concepts_generalise(text, intent):
    assert parse(text).intent == intent


@pytest.mark.parametrize("text", ["customer care number kya hai", "i care about my savings", "card"])
def test_short_words_are_not_fuzzy_matched(text):
    assert "LOSS" not in concepts_in(text)
    assert infer("customer care") is None


def test_precise_rules_win_over_concepts():
    assert parse("turn off online transactions on my card").intent == "card_channel"
    assert parse("hello").intent == "greeting"
    assert parse("hello good morning how much money is in my account").intent == "balance"


@pytest.mark.parametrize("text", ["zero balance account chahiye, kaunsa hai", "minimum balance kitna rakhna padta hai"])
def test_product_questions_are_not_personal_balance(text):
    assert parse(text).intent != "balance"


@pytest.mark.parametrize("text", ["Someone took money from my account and I did not do it.",
                                  "money was taken from my account without my permission",
                                  "I never made this payment, money got debited"])
def test_fraud_phrasings_found_by_audio_bench(text):
    # found by the audio benchmark: "did not" (not "didn't") read as a balance request
    assert parse(text).intent == "fraud_report"
