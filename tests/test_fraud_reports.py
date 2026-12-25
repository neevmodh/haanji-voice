"""An unknown person used the card or took money: HaanJi must hear a fraud report, never read out the balance."""
from __future__ import annotations

import pytest

from haanji.dialogue.nlu import detect_language, parse
from haanji.runtime import Runtime


@pytest.mark.parametrize("text", [
    "someone used my card without permission", "somebody withdrew money from my account", "someone else is using my card",
    "my money is gone from the account", "there is a transaction I did not make", "someone has taken money from my account",
    "kisi ne mera card use kiya", "kisi ne mere account se paise nikal liye", "mere account se paise gayab hain",
    "Kisi ne mere account se paise nikaal liye", "kisi ne mere account se paise nikaale hain", "mere account se paise nikaal liye kisi ne",
    "kisi aur ne paise nikaal liya",
    "मेरे खाते से किसी ने पैसे निकाल लिए", "किसी ने मेरा कार्ड इस्तेमाल किया", "मेरे पैसे गायब हो गए",
    "माझ्या खात्यातून कोणीतरी पैसे काढले", "कुणीतरी माझे कार्ड वापरले", "મારા ખાતામાંથી કોઈએ પૈસા કાઢી લીધા", "કોઈએ મારું કાર્ડ વાપર્યું"])
def test_a_report_is_heard(text):
    assert parse(text).intent == "fraud_report"


@pytest.mark.parametrize("text", [
    "can someone use my card abroad", "can somebody help me", "is someone there", "what happens if someone used my card",
    "kisi ne mujhe FD ke baare mein bataya", "mujhe apne account se paise nikaalne hain", "kisi ne bataya ki paise ATM se nikaalte hain", "kisi ne mere account mein paise bheje kya", "किसी ने मुझे लोन के बारे में बताया",
    "I want to withdraw money from my account", "mera balance kitna hai", "how much money is missing for minimum balance",
    "I did not make the EMI payment yet", "कोणी मदत करेल का", "કોઈ મને મદદ કરશે"])
def test_harmless_sentences_are_not_reports(text):
    assert parse(text).intent != "fraud_report"


# HaanJi offers to block the card after a report. Asking for the block in so many words takes the offer up: it used to be
# handed to a person with the card still open (found on the call page, 25 Dec 2026).
def _offered():
    rt = Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("maine kisi ko OTP bata diya")
    assert e.awaiting == "offer_block"
    return e


@pytest.mark.parametrize("text", ["mera debit card block karo", "haan card block kar do", "block my card", "please block it", "haan",
                                  "मेरा कार्ड ब्लॉक करो", "माझे कार्ड ब्लॉक करा", "મારું કાર્ડ બ્લોક કરો"])
def test_asking_for_the_block_takes_the_offer_up(text):
    e = _offered()
    r = e.handle(text)
    assert r.move == "VERIFY" and e.after_action_transfer == "FRAUD", r.text      # the caller is checked first, then asked


@pytest.mark.parametrize("text", ["nahi, block mat karo", "no, don't block my card", "kisi insaan se baat karao"])
def test_no_block_without_a_request(text):
    e = _offered()
    assert e.handle(text).move == "TRANSFER"


def test_the_kind_of_block_the_caller_names_is_kept(monkeypatch):
    e, asked = _offered(), []
    run = e._run
    monkeypatch.setattr(e, "_run", lambda intent, args: asked.append((intent, args)) or run(intent, args))
    e.handle("temporary block karo mera debit card")
    assert asked[0] == ("block_card", {"card": "debit", "mode": "temporary"})


@pytest.mark.parametrize("text", ["maine kisi ko OTP bata diya", "maine kisi ko otp de diya", "usne paise le liye"])
def test_these_reports_are_answered_in_hinglish(text):
    assert detect_language(text) == "hinglish"
