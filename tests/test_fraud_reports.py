"""An unknown person used the card or took money: HaanJi must hear a fraud report, never read out the balance."""
from __future__ import annotations

import pytest

from haanji.dialogue.nlu import parse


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
