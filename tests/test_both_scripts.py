"""The screen shows Hindi, Gujarati and Marathi in their own script, with the same words in Roman letters under them."""
import re

import pytest
from fastapi.testclient import TestClient

from haanji.api import app
from haanji.dialogue.templates import T as LINES
from haanji.lang.scripts import _data, heard_scripts, two_scripts

DEV, GUJ = re.compile(r"[\u0900-\u097F]"), re.compile(r"[\u0A80-\u0AFF]")


@pytest.mark.parametrize("said,native", [
    ("Mera balance batao.", "मेरा बैलेंस बताओ।"), ("Maru balance ketlu che?", "મારું બેલેન્સ કેટલું છે?"), ("Mazha balance kiti aahe?", "माझा बॅलन्स किती आहे?")])
def test_the_callers_words_are_shown_in_both(said, native):
    both = heard_scripts(said, "en")
    assert both["native"] == native and both["roman"] == said


def test_english_and_digits_are_shown_once():
    assert heard_scripts("What is my balance?", "gu") is None and two_scripts("Sure.", "en") is None and heard_scripts("3257", "hinglish") is None


@pytest.mark.parametrize("lang,text,roman", [
    ("gu", "આપના Digital ખાતા, છેલ્લા અંક 0002, માં બેલેન્સ ₹4,39,895 છે.", "Aapna Digital khata, chhella ank 0002, ma balance ₹4,39,895 chhe."),
    ("mr", "2 वर्षांच्या एफडी वर वार्षिक 7.0 टक्के व्याज मिळते.", "2 varshanchya FD var varshik 7.0 takke vyaaj milte."),
    ("hi", "आपको कौन सा लोन चाहिए?", "Aapko kaun sa loan chahiye?")])
def test_replies_read_well_in_roman_letters(lang, text, roman):
    assert two_scripts(text, lang)["roman"] == roman


def _lines():
    for key, by_lang in LINES.items():
        for lang in ("hinglish", "hi", "gu", "mr"):
            for t in ([by_lang[lang]] if isinstance(by_lang.get(lang), str) else by_lang.get(lang) or []):
                if isinstance(t, str):
                    yield key, lang, re.sub(r"\{\w+\}", "₹4,39,895.50", t)


def test_no_number_changes_and_no_letter_is_left_behind_in_any_line_haanji_can_say():
    seen = 0
    for key, lang, text in _lines():
        both = two_scripts(text, lang)
        if both:
            seen += 1
            for other in (both["native"], both["roman"]):
                assert re.findall(r"\d[\d,.]*\d|\d", other) == re.findall(r"\d[\d,.]*\d|\d", text), (key, lang)
            assert not DEV.search(both["roman"]) and not GUJ.search(both["roman"]), (key, lang, both["roman"])
    assert seen > 200


def test_most_words_of_a_hindi_line_are_in_devanagari():
    left = total = 0
    for _, lang, text in _lines():
        if lang == "hinglish" and (both := two_scripts(text, lang)):
            total += len(re.findall(r"[A-Za-z]+", text))
            left += len(re.findall(r"[A-Za-z]+", both["native"]))
    assert left / total < 0.12, (left, total)


def test_every_listed_word_is_written_in_devanagari():
    assert all(re.fullmatch(r"[\u0900-\u097F -]+", v) for v in _data()[0].values())


def test_the_call_and_its_record_carry_both():
    c = TestClient(app)
    d = c.post("/api/calls", json={"customer_index": 0}).json()
    h = {"X-HaanJi-State": d["state"]}
    r = c.post(f"/api/calls/{d['call_id']}/say", json={"text": "Mera balance batao"}, headers=h).json()
    assert r["heard_both"]["native"] == "मेरा बैलेंस बताओ" and DEV.search(r["both"]["native"]) and r["both"]["roman"] == r["text"]
    steps = c.get(f"/api/calls/{d['call_id']}/record", headers={"X-HaanJi-State": r["state"]}).json()["steps"]
    caller = next(s for s in steps if s["type"] == "caller")
    assert caller["both"]["native"] == "मेरा बैलेंस बताओ" and caller["text"] == "Mera balance batao"


def test_ki_is_written_as_the_word_that_is_meant():
    assert "लिए कि आप" in two_scripts("Yeh pakka karne ke liye ki aap hi baat kar rahe hain.", "hinglish")["native"]
    assert "कार्ड की जानकारी" in two_scripts("Card ki jaankari", "hinglish")["native"]
