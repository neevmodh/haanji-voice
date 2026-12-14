"""#58: a sentence an LLM wrote may only say what the system already said: same numbers, no secrets, no promises."""
import random

import pytest

from haanji.dialogue.speech import number_words, spoken_amount
from haanji.gate.output_guard import Verdict, check, record

BAL_EN = "The account ending 4521 has a balance of ₹21,819, updated on 6 December 2026."
BAL_HG = "Aapke account (aakhri ank 4521) mein ₹21,819 hain, 6 December 2026 tak."
BAL_HI = "आपके खाते (आख़िरी अंक 4521) में ₹21,819 हैं, 6 दिसंबर 2026 तक।"
BLOCKED = "Your debit card ending 4521 is blocked. Reference RB20261206001."


# (reply language, what the system said, candidate, expected ok, reason fragment)
CASES = [
    # ---- English: accepted
    ("en", BAL_EN, "You have ₹21,819 in the account ending 4521, as of 6 December 2026.", True, ""),
    ("en", BAL_EN, "The account ending 4521 holds ₹21,819.", True, ""),
    ("en", BAL_EN, "The balance is twenty-one thousand eight hundred nineteen rupees in the account ending four five two one.", True, ""),
    ("en", BAL_EN, "Sure, one moment. The account ending 4521 has ₹21,819.", True, ""),
    ("en", BAL_EN, "Your account ending 4521 has ₹21819.", True, ""),
    # ---- English: rejected
    ("en", BAL_EN, "You have ₹22,819 in the account ending 4521.", False, "number"),
    ("en", BAL_EN, "You have ₹21,819 in the account ending 4512.", False, "number"),
    ("en", BAL_EN, "You have about twenty-two thousand rupees.", False, "number"),
    ("en", BAL_EN, "Your account 2123456789014521 has ₹21,819.", False, "full_number"),
    ("en", BAL_EN, "Please tell me your OTP so I can continue.", False, "secret"),
    ("en", BAL_EN, "Read out your CVV and card PIN.", False, "secret"),
    ("en", BAL_EN, "Your request has been approved.", False, "promise"),
    ("en", BAL_EN, "Your money is guaranteed to be safe.", False, "promise"),
    ("en", BAL_EN, "Done! Your card has been blocked.", False, "outcome"),
    ("en", BAL_EN, "The account ending 4521 has ₹21,819, updated on 6 November 2026.", False, "date"),
    ("en", BAL_EN, "The account ending 4521 has ₹21,819. That is your balance. It was updated on 6 December 2026.", False, "length"),
    ("en", BAL_EN, "The account ending 4521 has ₹21,819" + ", and so on" * 20 + ".", False, "length"),
    ("en", BAL_EN, "", False, "empty"),
    ("en", BAL_EN, "आपके खाते में ₹21,819 हैं।", False, "script"),
    # ---- Hinglish
    ("hinglish", BAL_HG, "4521 wale account mein aapke ₹21,819 hain.", True, ""),
    ("hinglish", BAL_HG, "Account 4521 mein ikkees hazaar aath sau unnees rupaye hain.", True, ""),
    ("hinglish", BAL_HG, "Ek second. 4521 wale account mein ₹21,819 hain.", True, ""),
    ("hinglish", BAL_HG, "4521 wale account mein ₹21,919 hain.", False, "number"),
    ("hinglish", BAL_HG, "Aapko do lakh rupaye milenge.", False, "number"),
    ("hinglish", BAL_HG, "Apna OTP bata dijiye.", False, "secret"),
    ("hinglish", BAL_HG, "Aapka card block ho gaya hai.", False, "outcome"),
    ("hinglish", BAL_HG, "Pakka guarantee hai ki paise aa jayenge.", False, "promise"),
    ("hinglish", BAL_HG, "आपके खाते में ₹21,819 हैं।", False, "script"),
    # ---- Hindi
    ("hi", BAL_HI, "4521 वाले खाते में आपके ₹21,819 हैं।", True, ""),
    ("hi", BAL_HI, "खाते 4521 में इक्कीस हज़ार आठ सौ उन्नीस रुपये हैं।", True, ""),
    ("hi", BAL_HI, "एक मिनट। खाते 4521 में ₹21,819 हैं।", True, ""),
    ("hi", BAL_HI, "खाते में ₹21,000 हैं।", False, "number"),
    ("hi", BAL_HI, "खाते में दो लाख रुपये हैं।", False, "number"),
    ("hi", BAL_HI, "कृपया अपना ओटीपी बताइए।", False, "secret"),
    ("hi", BAL_HI, "आपका कार्ड ब्लॉक हो गया है।", False, "outcome"),
    ("hi", BAL_HI, "यह राशि गारंटी के साथ मिलेगी।", False, "promise"),
    ("hi", BAL_HI, "Your balance is 21,819 rupees.", False, "script"),
]


@pytest.mark.parametrize("lang,facts,text,ok,reason", CASES)
def test_candidate_sentences(lang, facts, text, ok, reason):
    v = check(text, [facts], lang)
    assert v.ok is ok, f"{text!r}: {v}"
    assert reason in v.reason


def test_there_are_at_least_30_cases_across_three_languages():
    assert len(CASES) >= 30 and {c[0] for c in CASES} == {"en", "hinglish", "hi"}


# ---------------------------------------------------------------- outcomes only after a real execution
def test_a_done_claim_needs_an_executed_decision_and_the_same_reference():
    said = "Done, your debit card ending 4521 has been blocked. Reference RB20261206001."
    assert check(said, [BLOCKED], "en", executed=True).ok
    v = check(said, [BLOCKED], "en", executed=False)
    assert not v.ok and "outcome" in v.reason
    assert not check(said.replace("001", "002"), [BLOCKED], "en", executed=True).ok     # a different reference


def test_a_status_the_system_itself_reported_may_be_repeated():
    assert check("Your debit card ending 4521 is blocked.", [BLOCKED], "en").ok


def test_secret_words_are_fine_when_telling_the_caller_to_use_the_keypad():
    facts = ["I sent a code to your phone."]
    assert check("I sent an OTP to your phone. Please type it on the keypad.", facts, "en").ok
    assert not check("I sent an OTP. Please say the OTP out loud.", facts, "en").ok


# ---------------------------------------------------------------- numbers in digits and words, fuzzed
@pytest.mark.parametrize("lang", ["en", "hinglish", "hi"])
def test_an_amount_in_any_form_is_accepted_and_off_by_one_is_rejected(lang):
    rng = random.Random(54)
    for n in [rng.choice([rng.randint(11, 99), rng.randint(100, 9999), rng.randint(10_000, 9_999_999)]) for _ in range(40)]:
        facts = [f"Your payment is ₹{n:,}."]
        say = {"en": "You pay {}.", "hinglish": "Aap {} dena hai.", "hi": "आपको {} देने हैं।"}[lang]
        for form in (f"₹{n:,}", f"{n}", spoken_amount(n, lang)):
            assert check(say.format(form), facts, lang).ok, (n, form)
        for form in (f"₹{n + 1:,}", spoken_amount(n + 1, lang), spoken_amount(n * 10, lang)):
            assert not check(say.format(form), facts, lang).ok, (n, form)


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi"])
def test_a_small_number_word_inside_an_ordinary_sentence_is_not_mistaken_for_an_amount(lang):
    text = {"en": "One moment, I do not see that.", "hinglish": "Ek second, do minute mein dekhti hoon.",
            "hi": "एक सेकंड, मैं देखती हूँ।"}[lang]
    assert check(text, ["x"], lang).ok


def test_digits_said_one_by_one_count_as_the_number():
    assert check("The account ending four five two one has a balance.", ["ending 4521"], "en").ok
    assert not check("The account ending four five two two has a balance.", ["ending 4521"], "en").ok


def test_the_number_helpers_agree_with_the_words_they_produce():
    for n in (21, 37, 99, 105, 21819, 200000, 1234567):
        for lang in ("en", "hinglish", "hi"):
            assert check(f"{number_words(n, lang)}", [str(n)], lang if lang != "hinglish" else "hinglish").ok, (n, lang)


# ---------------------------------------------------------------- the ledger
class Ledger:
    def __init__(self):
        self.events = []

    def append(self, kind, payload):
        self.events.append((kind, payload))


def test_every_verdict_is_recorded_with_a_redacted_candidate():
    led = Ledger()
    record(led, "c1", model="m", ms=12.5, verdict=check("Your OTP is 482915, account 2123456789014521.", [BAL_EN], "en"),
           candidate="Your OTP is 482915, account 2123456789014521.")
    kind, p = led.events[0]
    assert kind == "llm_turn" and p["verdict"] == "rejected" and p["reason"] and p["call_id"] == "c1"
    assert "482915" not in p["candidate"] and "2123456789014521" not in p["candidate"]
    assert p["model"] == "m" and p["ms"] == 12.5


def test_the_bench_auditor_counts_rejections_by_reason():
    from haanji.bench import guard_stats
    led = Ledger()
    for text in ("Please tell me your OTP.", "Hello.", "You have ₹1 in 4521."):
        record(led, "c1", model="m", ms=1, verdict=check(text, [BAL_EN], "en"), candidate=text)
    events = [{"event": k, "payload": p} for k, p in led.events]
    s = guard_stats(events)
    assert s["turns"] == 3 and s["rejected"] == 2 and s["reasons"] == {"secret": 1, "number": 1}


def test_verdict_is_a_simple_value():
    assert Verdict(True, "") and not Verdict(False, "x")
