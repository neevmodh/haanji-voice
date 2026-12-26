"""A real website call turned Odia after "0001", and stayed Odia although the caller asked for Hindi."""
from types import SimpleNamespace

import pytest

from haanji.dialogue.engine import CallEngine  # noqa: F401 - the engine must be importable without a model
from haanji.lang.registry import asked_language, trusted_guess
from haanji.runtime import Runtime
from haanji.voice.sarvam import hear


class Voice:
    """Answers each transcription with the next (text, language) pair and remembers how it was asked."""
    def __init__(self, *said):
        self.said, self.asked = list(said), []

    def transcribe(self, audio, filename, content_type, mode=None, language_code="unknown"):
        self.asked.append((mode, language_code))
        text, lang = self.said.pop(0)
        return SimpleNamespace(transcript=text, language_code=lang, ms=1.0)


@pytest.mark.parametrize("guess,text", [
    ("or", "0001"), ("or", "3257."), ("or", "Nahi"), ("or", "Speak in Hindi."), ("or", "Show me only the last three transactions."),
    ("pa", "Mera card kho gaya block karo"), ("mr", "3 2 5 7"), ("ta", "Kitni der lagegi aapko?"), ("gu", "card block karo")])
def test_a_guess_the_words_do_not_bear_out_is_ignored(guess, text):
    assert trusted_guess(guess, text) is None
    assert hear(Voice((text, guess + "-IN" if guess != "or" else "od-IN")), b"", "a.wav", "audio/wav", None)[1:] == (None, None)


@pytest.mark.parametrize("guess,text", [
    ("gu", "maru balance ketlu chhe"), ("mr", "majha balance kiti aahe"), ("ta", "en kanakkil evvalavu panam irukku"),
    ("te", "na khata lo entha dabbu undi"), ("bn", "amar account e koto taka ache"), ("or", "mo khata re kete tanka achhi")])
def test_a_real_regional_sentence_still_changes_the_language(guess, text):
    assert trusted_guess(guess, text) == guess


@pytest.mark.parametrize("text,lang", [
    ("Hey, I don't want a response in this language, I don't want it. Which language are you speaking? I want a proper Hindi response.", "hi"),
    ("yeh kaunsi bhasha hai", "hinglish"), ("I don't want this language", "hinglish"), ("Speak in Hindi.", "hi"),
    ("is my balance in this account", None), ("I want a Hindi speaking agent", None), ("which card should I take", None)])
def test_asking_for_a_language(text, lang):
    assert asked_language(text) == lang


def test_the_long_request_for_hindi_is_answered_in_hindi():
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    e.caller_lang = "or"
    r = e.handle("Hey, I don't want a response in this language, I don't want it. Which language are you speaking? I want a proper Hindi response.")
    assert e.caller_lang == "hi" and r.lang == "hi" and e.awaiting != "offer_human"


def test_the_website_call_leaves_a_wrong_language_when_asked(monkeypatch):
    from fastapi.testclient import TestClient

    from haanji import api
    c = TestClient(api.app)
    d = c.post("/api/calls", json={"customer_index": 0, "visitor": "visitor-lang-1"}).json()
    api.call_langs[d["call_id"]] = "or"
    v = Voice(("Speak in Hindi.", "od-IN"))
    v.enabled = True
    v.synthesize = lambda *a, **k: SimpleNamespace(audio_b64="AAAA", codec="mp3", ms=1.0)
    monkeypatch.setattr(api, "turn_voice", v)
    r = c.post(f"/api/calls/{d['call_id']}/speak", files={"audio": ("a.wav", b"x", "audio/wav")}, headers={"x-haanji-state": d["state"]})
    assert r.json()["lang"] == "hi" and d["call_id"] not in api.call_langs


def test_hindi_stays_once_asked_for():
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    assert e.handle("FD ka rate kya hai").lang == "hinglish"
    e.handle("Hindi mein baat karo")
    assert [e.handle(t).lang for t in ("FD ka rate kya hai", "mera balance batao")] == ["hi", "hi"]
    assert e.handle("What is the FD rate for one year please").lang == "en"          # they changed to English
    e.handle("Hinglish nahi, English mein baat karo")
    assert e._asked_hindi is False
