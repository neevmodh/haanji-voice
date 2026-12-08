import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.engine import CallEngine
from haanji.dialogue.nlu import detect_language
from haanji.dialogue.templates import PACKS
from haanji.gate import PolicyGate
from haanji.kb import KnowledgeBase
from haanji.lang.registry import LANGS, from_sarvam, reply_language, stt_plan


@pytest.mark.parametrize("text,lang", [
    ("मेरा बैलेंस कितना है", "hi"),
    ("माझ्या खात्यात किती शिल्लक आहे", "mr"),
    ("મારું બેલેન્સ કેટલું છે", "gu"),
    ("ਮੇਰਾ ਬੈਲੇਂਸ ਕਿੰਨਾ ਹੈ", "pa"),
    ("আমার ব্যালেন্স কত", "bn"),
    ("ମୋ ବାଲାନ୍ସ କେତେ", "or"),
    ("என் இருப்பு எவ்வளவு", "ta"),
    ("నా బ్యాలెన్స్ ఎంత", "te"),
    ("ನನ್ನ ಬ್ಯಾಲೆನ್ಸ್ ಎಷ್ಟು", "kn"),
    ("എന്റെ ബാലൻസ് എത്ര", "ml"),
    ("mera balance kitna hai", "hinglish"),
    ("what is my balance", "en"),
])
def test_detects_language_from_script_and_words(text, lang):
    assert detect_language(text) == lang


def test_every_language_maps_to_a_speakable_pack():
    assert {"en", "hinglish", "hi"} <= PACKS
    for code in LANGS:
        assert reply_language(code, PACKS) in PACKS
    assert from_sarvam("ta-IN") == "ta" and from_sarvam("od-IN") == "or" and from_sarvam(None) is None
    assert stt_plan("ta") == ("translate", "ta-IN") and stt_plan(None) == (None, "unknown")


def _engine():
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    return CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"]), c


def test_tamil_caller_is_understood_via_translation_and_told_once():
    e, c = _engine()
    e.greet()
    r = e.handle("What is the FD rate for senior citizens for one year", lang_hint="ta")
    assert r.move == "ANSWER" and "Tamil" in r.text and "7.75" in r.text
    r2 = e.handle("And for two years", lang_hint="ta")
    assert "Tamil" not in r2.text                       # the note is said once
    r3 = e.handle("agent", lang_hint="ta")
    assert r3.move == "TRANSFER" and r3.handoff["language"] == "Tamil"


def test_still_needs_verification_in_any_language():
    e, c = _engine()
    e.greet()
    r = e.handle("Block my debit card, it was stolen", lang_hint="te")
    assert r.move == "VERIFY"
    assert e.gate._bank.debit_card(c["cif_id"])["status"] == "ACTIVE"


def test_translated_turns_are_logged_in_the_callers_language():
    from haanji.ledger import CallLedger
    led = CallLedger(":memory:")
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"], audit=led)
    e.greet()
    e.handle("What is the FD rate for senior citizens", lang_hint="ta")
    turns = [x["payload"] for x in led.events() if x["event"] == "turn" and x["payload"]["role"] == "caller"]
    assert turns[-1]["lang"] == "ta"


def test_digit_only_turn_keeps_the_language():
    # found on the live site: the spoken last-4 "paanch paanch chhe aath" flipped replies to English
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"])
    e.greet()
    e.handle("mera debit card kho gaya hai block karo")
    assert e.lang == "hinglish"
    e.handle("Paanch paanch chhe aath.")
    assert e.lang == "hinglish"
    e.handle("4 5 2 1")
    assert e.lang == "hinglish"
