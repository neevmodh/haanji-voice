import re

import pytest

from haanji.dialogue.templates import DEPARTMENTS, PACKS, T, WORDS
from haanji.kb import KnowledgeBase
from haanji.lang.packs import load_packs, pack_status

_PH = re.compile(r"\{(\w+)\}")
REGIONAL = sorted(load_packs())


def test_regional_packs_are_complete_and_marked_as_drafts():
    assert {"gu", "mr"} <= set(REGIONAL)
    assert set(REGIONAL) <= PACKS
    assert all(s.startswith("draft") or s == "reviewed" for s in pack_status().values())


@pytest.mark.parametrize("lang", REGIONAL)
def test_every_sentence_keeps_exactly_the_same_placeholders(lang):
    for key, by_lang in T.items():
        assert set(_PH.findall(by_lang[lang])) == set(_PH.findall(by_lang["en"])), (lang, key)
    for key, by_lang in WORDS.items():
        assert set(_PH.findall(by_lang[lang])) == set(_PH.findall(by_lang["en"])), (lang, key)
    assert all(lang in d for d in DEPARTMENTS.values())


@pytest.mark.parametrize("lang", REGIONAL)
def test_every_knowledge_card_speaks_the_language_and_keeps_its_value(lang):
    for card in KnowledgeBase().cards:
        assert lang in card["say"], card["id"]
        assert "{value}" in card["say"][lang] or "{value}" not in card["say"]["en"], card["id"]


@pytest.mark.parametrize("lang", REGIONAL)
def test_pack_never_asks_for_a_secret_aloud(lang):
    from haanji.gate.masking import contains_secret_request
    for key, by_lang in T.items():
        if key not in ("otp_sent", "otp_fail", "secret_warning"):
            assert not contains_secret_request(by_lang[lang]), (lang, key)


@pytest.mark.parametrize("q", ["સીનિયર સિટીઝન માટે એફડી દર શું છે?", "સિનિયર સિટીઝન માટે એફડી દર શું છે?",
                               "सीनियर सिटीजन एफडी दर किती", "सिनियर सिटिजन एफडी दर किती"])
def test_senior_rate_regardless_of_vowel_spelling(q):
    # found in a live speech test: STT wrote સીનિયર, and the general rate was quoted instead
    hits = KnowledgeBase().search(q)
    assert hits and hits[0].card["id"] == "fd_rate_senior_1y"
