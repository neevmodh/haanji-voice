"""A caller went from English to Gujarati to Marathi in one call and was answered in English each time (27 December 2026)."""
import pytest

from haanji.dialogue import chat
from haanji.lang.registry import other_language
from haanji.lang.roman import spoken_language, to_native
from haanji.runtime import Runtime


@pytest.fixture
def e():          # a customer with two savings accounts, ending 6882 and 2448
    rt = Runtime.create()
    c = rt.new_call(list(rt.bank._customers.values())[4]["mobile"], translator=None)
    c.greet()
    c.digits = rt.bank.debit_card("CIF100004")["last4"]
    return c


def test_the_call_as_it_happened(e):
    assert e.handle("What is my balance?").lang == "en"
    assert e.handle(e.digits).lang == "en"
    second = e.handle("The second one.")
    assert second.lang == "en" and "2448" in second.text
    gu = e.handle("Maru balance kitlu che?")
    assert gu.lang == "gu" and "બેલેન્સ" in gu.text
    mr = e.handle("Mazha balance kiti aahe?")
    assert mr.lang == "mr" and "शिल्लक" in mr.text
    assert e.handle("Mujhe kisi insaan se baat karni hai.").lang == "hinglish"


def test_every_sentence_is_answered_in_its_own_language(e):
    for said, lang in [("Be varshni FD par ketlu vyaj malshe?", "gu"), ("What is the interest rate for a two year FD?", "en"),
                       ("Don varshanchya FDvar kiti vyaj milel?", "mr"), ("2 saal ki FD par kitna byaj milega?", "hinglish"),
                       ("Be varshni FD par ketlu vyaj malshe?", "gu"), ("Don varshanchya FDvar kiti vyaj milel?", "mr")]:
        r = e.handle(said)
        assert r.lang == lang and "7.5" in r.text, (said, r.lang, r.text)


def test_gujarati_card_loss_in_roman_letters_starts_the_block(e):
    r = e.handle("Maru card khovai gayu che.")
    assert r.lang == "gu" and e.pending and e.pending["intent"] == "block_card"


def test_marathi_card_block_in_roman_letters(e):
    r = e.handle("Mazhe card block kara.")
    assert r.lang == "mr" and e.pending and e.pending["intent"] == "block_card"


def test_digits_and_a_bare_yes_stay_in_the_language_of_the_call(e):
    e.handle("Maru balance ketlu che?")
    assert e.handle("ek ek").lang == "gu" and e.handle(e.digits).lang == "gu"
    assert to_native("no", "gu") == "no" and to_native("yes", "mr") == "yes"       # a refusal is never turned into another word


def test_choosing_an_account_in_gujarati(e):
    e.handle("Maru balance ketlu che?")
    e.handle(e.digits)
    r = e.handle("Beeju khaatu.")
    assert r.lang == "gu" and "2448" in r.text


@pytest.mark.parametrize("said,lang", [
    ("mera card kho gaya block karo", "hinglish"), ("I lost my debit card.", "en"), ("The second one.", "en"), ("balance batao", "hinglish"),
    ("maru card khovai gaya", "gu"), ("ek paanch chhe aath", None), ("0001", None), ("Zenith Plus", None), ("haan", None)])
def test_which_language(said, lang):
    assert spoken_language(said, "hinglish") == lang


def test_a_language_haanji_does_not_talk_in_is_answered_with_the_four_it_does(e):
    said = "en kanakkil evvalavu panam irukku"
    assert other_language("ta-IN", said) == "ta"
    r = e.handle(said, lang_hint="ta")
    assert "Gujarati" in r.text and "Marathi" in r.text and r.lang == "en"
    assert e.handle("Mera balance batao").lang == "hinglish"


def test_a_wrong_label_does_not_matter():
    assert other_language("pa-IN", "Mera card kho gaya block karo") is None
    assert other_language("od-IN", "maru balance ketlu che") is None


@pytest.mark.parametrize("lang,reply,ok", [
    ("gu", "વાહ, સાંભળીને આનંદ થયો! બોલો, શું કામ હતું?", True), ("mr", "वा, ऐकून छान वाटलं! बोला, काय काम होतं?", True),
    ("gu", "તમારા ખાતામાં ઘણા પૈસા છે.", False), ("mr", "काळजी करू नका, सगळं ठीक होईल.", False), ("gu", "हाँ, बोलिए।", False),
    ("mr", "मैं सुन रही हूँ, बोलिए।", False), ("gu", "પાંચ વાગ્યા છે.", False), ("mr", "मी तुम्हाला एसएमएस पाठवते.", False)])
def test_small_talk_in_marathi_and_gujarati_is_checked_too(lang, reply, ok):
    assert (chat.problem(reply, lang) is None) == ok


@pytest.mark.parametrize("asked,then,lang,rate", [
    ("FD ka rate kya hai?", "Ruko, 2 saal ka batao", "hinglish", "7.5"), ("FD ka rate kya hai?", "2 saal ka batao", "hinglish", "7.5"),
    ("What is the FD rate?", "No, tell me for two years", "en", "7.5"), ("FD par ketlu vyaj male che?", "be varsh nu kaho", "gu", "7.5"),
    ("FDvar kiti vyaj milte?", "don varshacha sanga", "mr", "7.5")])
def test_another_length_of_time_after_an_fd_rate(e, asked, then, lang, rate):
    e.handle(asked)
    r = e.handle(then)
    assert r.lang == lang and rate in r.text


def test_gold_loan_heard_as_coal_loan(e):
    r = e.handle("Coal loan chahiye.")
    assert "Gold loan" in r.text and r.move != "TRANSFER"


def test_the_voice_of_a_gujarati_turn_is_kept_for_the_replay(e):
    e.handle("Maru balance ketlu che?")
    assert e.turn_masked is False
    e.handle("my card number is 4111 1111 1111 1111")
    assert e.turn_masked is True


@pytest.mark.parametrize("said,lang", [
    ("Mujhe loan chahiye", "hinglish"), ("Koi loan chahiye?", "hinglish"), ("I need a loan", "en"), ("I want to apply for a loan", "en"),
    ("loan ke liye apply karna hai", "hinglish"), ("Mare loan joiye che", "gu"), ("Mala loan pahije", "mr"), ("मुझे लोन चाहिए", "hi")])
def test_a_plain_wish_for_a_loan_asks_which_one(e, said, lang):
    r = e.handle(said)
    assert r.lang == lang and r.move == "CLARIFY" and not r.end_call and e.awaiting == "loan_type" and e.pending is None
    assert e.handle({"gu": "gold", "mr": "gold"}.get(lang, "gold loan")).move != "TRANSFER"
