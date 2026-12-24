"""Sentences from the audit of 25 December 2026 that got a wrong, robotic or unhelpful reply. The customers and cards
here are the synthetic ones."""
import pytest

from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime


def _call(rt=None, verified=False, first=None):
    rt = rt or Runtime.create()
    c = next(c for c in rt.bank._customers.values() if c["debit_card"] and c["credit_card"] and c["fd"])
    e = rt.new_call(c["mobile"])
    e.greet()
    if first:
        e.handle(first)
        if e.awaiting == "auth":
            e.handle(c["debit_card"]["last4"])
    return rt, c, e


# ------------------------------------------------------------------ goodbyes
@pytest.mark.parametrize("words", ["aur kuch nahi", "nahi", "no that's it", "nothing else, thanks", "और कुछ नहीं", "ના, બસ", "नाही, बस", "bas ho gaya",
                                   "no thank you", "nahi shukriya", "that's all for now", "kuch nahi chahiye"])
def test_an_ordinary_goodbye_closes_politely(words):
    _, _, e = _call(first="2 saal ki fd ka rate")
    assert "anything_else" in e._last_keys
    e.handle(words)
    assert e.awaiting == "csat"


@pytest.mark.parametrize("words", ["nahi samjha", "no wait, block my card", "aur ek sawal hai"])
def test_a_no_with_more_to_say_is_not_a_goodbye(words):
    _, _, e = _call(first="2 saal ki fd ka rate")
    e.handle(words)
    assert e.awaiting != "csat"


# ------------------------------------------------------------------ money and amounts
@pytest.mark.parametrize("words", ["mere account se 2000 rupaye gayab hai", "₹2000 missing from my account", "mera paisa kam ho gaya", "account se paise kam hain",
                                   "मेरे खाते से 2000 रुपये गायब हैं", "મારા ખાતામાંથી 2000 રૂપિયા ગાયબ છે", "माझ्या खात्यातून 2000 रुपये गायब झाले"])
def test_missing_money_is_a_safety_matter(words):
    p = parse(words)
    assert p.intent == "fraud_report" and "last4" not in p.slots


@pytest.mark.parametrize("words", ["5000 rupaye transfer kiye the", "Rs 2500 kahan gaye", "₹1500 ka payment"])
def test_an_amount_is_never_a_card_ending(words):
    assert "last4" not in parse(words).slots


def test_a_card_ending_is_still_heard():
    assert parse("block my card ending 4521").slots["last4"] == "4521"
    assert parse("4521").slots["last4"] == "4521"


@pytest.mark.parametrize("words", ["my card got swallowed by the ATM machine", "card machine ne kha liya", "mera card atm mein phas gaya", "कार्ड मशीन में फँस गया"])
def test_a_card_kept_by_the_machine_is_protected(words):
    assert parse(words).intent == "block_card"


# ------------------------------------------------------------------ the block journey
def test_the_difference_between_the_blocks_is_explained_and_the_question_stays():
    _, c, e = _call(first="mera debit card block karo")
    assert e.awaiting == "otp"
    e2 = _call()[2]
    e2.handle("block my debit card")
    r = e2.handle("temporary aur permanent mein kya farak hai")
    assert "block_modes" in e2._last_keys and e2.awaiting == "auth"
    assert "mode" not in e2.pending["args"]


def test_the_mode_said_while_choosing_a_card_is_kept():
    rt, c, e = _call(first="card block karna hai")
    e.keypad(rt.sms_outbox[e.s.call_id])
    assert e.clarify["field"] == "card"
    e.handle("temporary")
    assert e.awaiting == "clarify" and e.clarify["field"] == "card"
    e.handle("debit wala")
    assert e.awaiting == "confirm" and e.s.pending.params["mode"] == "temporary"


@pytest.mark.parametrize("ask, answer", [("block both my cards", None), ("card block karna hai", "dono"), ("मेरे दोनों कार्ड ब्लॉक करो", None)])
def test_both_cards_are_done_one_after_the_other_each_with_its_own_yes(ask, answer):
    rt, c, e = _call(first=ask)
    e.keypad(rt.sms_outbox[e.s.call_id])
    if answer:
        e.handle(answer)
    if e.awaiting == "clarify":
        assert e.clarify["field"] == "mode"
        e.handle("temporary")
    e.handle("haan")
    assert len(e.actions) == 1 and e.awaiting == "confirm"
    e.handle("haan")
    assert {a["detail"]["kind"] for a in e.actions} == {"debit", "credit"}
    assert {a["detail"]["status"] for a in e.actions} == {"TEMP_BLOCKED"}


def test_no_to_the_second_card_leaves_it_alone():
    rt, c, e = _call(first="block both my cards temporarily")
    e.keypad(rt.sms_outbox[e.s.call_id])
    e.handle("haan")
    e.handle("nahi")
    assert len(e.actions) == 1 and e.awaiting is None


# ------------------------------------------------------------------ things only the bank's team can do
@pytest.mark.parametrize("words", ["my father passed away, what do I do about his account", "mere papa guzar gaye, unka account kya hoga", "पिताजी का देहांत हो गया, उनके खाते का क्या होगा",
                                   "माझे वडील वारले, त्यांच्या खात्याचे काय", "મારા પિતાનું અવસાન થયું છે, એમના ખાતાનું શું"])
def test_a_death_is_met_with_care_and_a_person(words):
    _, _, e = _call()
    r = e.handle(words)
    assert e._last_keys[0] == "bereavement" and e.awaiting == "offer_human" and not r.card
    assert e.handle("haan" if "मा" not in words else "हो").move == "TRANSFER"


@pytest.mark.parametrize("words", ["how do I close my account", "mera account band karna hai", "खाता बंद करवाना है", "naam change karwana hai", "kyc update karna hai", "મારું ખાતું બંધ કરવું છે"])
def test_account_changes_go_to_the_team(words):
    _, _, e = _call()
    r = e.handle(words)
    assert "account_service" in e._last_keys and e.awaiting == "offer_human" and not r.card


@pytest.mark.parametrize("words", ["fd close karni hai early", "close loan early", "mera card band karo", "online band karo"])
def test_other_closings_are_not_an_account_closure(words):
    assert parse(words).intent != "account_service"


# ------------------------------------------------------------------ the right card or none
def test_a_word_shared_by_every_question_is_not_a_match():
    from haanji.kb import KnowledgeBase
    assert not KnowledgeBase().search("mera account")


def test_a_business_owner_gets_the_business_account():
    _, _, e = _call()
    r = e.handle("chhota business hai, konsa account kholun")
    assert r.card == "current_account"


@pytest.mark.parametrize("words, card", [("મારે હોમ લોન જોઈએ છે", "home_loan"), ("ગોલ્ડ લોન વિશે કહો", "gold_loan"), ("मला गोल्ड लोन हवे आहे", "gold_loan")])
def test_a_named_loan_in_gujarati_or_marathi_is_that_loan(words, card):
    _, _, e = _call()
    r = e.handle(words)
    assert r.card is None or r.card.startswith(card)


# ------------------------------------------------------------------ the brief's own follow-up
def test_how_much_will_i_receive_from_it_without_a_start_date():
    from datetime import date
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if c["debit_card"] and c["fd"])
    rt.bank.as_of = date.today().isoformat()
    c["fd"].update(start_date=None, fd_balance=100000, interest_rate=8.0, maturity_date=f"{date.today().year + 1}-{date.today():%m-%d}")
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("when does my fd mature")
    e.handle(c["debit_card"]["last4"])
    r = e.handle("how much will I receive from it?")
    assert "fd_estimate" in e._last_keys and "1,08,2" in r.text and "estimate" in r.text.lower()


# ------------------------------------------------------------------ languages
@pytest.mark.parametrize("words", ["झिरो बॅलन्स खाते आहे का", "ઝીરો બેલેન્સ ખાતું છે?", "ज़ीरो बैलेंस अकाउंट है क्या"])
def test_a_zero_balance_question_is_not_the_callers_own_balance(words):
    assert parse(words).intent != "balance"


@pytest.mark.parametrize("words", ["माझी शिल्लक किती आहे", "मला बॅलन्स सांगा", "મારું બેલેન્સ કહો", "मेरा बैलेंस बताओ"])
def test_the_callers_own_balance_is_still_heard(words):
    assert parse(words).intent == "balance"


def test_a_value_is_written_in_the_sentences_own_script():
    from haanji.kb.store import _own_script
    assert _own_script("₹15 lakh तक मिलता है", "तक मिलता है") == "₹15 लाख तक मिलता है"
    assert _own_script("₹15 lakh સુધી", "સુધી") == "₹15 લાખ સુધી" and _own_script("up to ₹15 lakh", "up to") == "up to ₹15 lakh"


def test_the_common_gujarati_spelling_of_block_is_understood():
    assert parse("મારું કાર્ડ બ્લોક કરી દો").intent == "block_card"
    assert parse("મારું કાર્ડ અનબ્લોક કરો").intent == "unblock_card"


@pytest.mark.parametrize("words, lang", [("can you speak marathi", "mr"), ("gujarati mein baat karo", "gu"), ("तुम्ही मराठीत बोलू शकता का", "mr"), ("hindi mein bolo", "hi"),
                                         ("English mein baat kijiye", "en"), ("ગુજરાતીમાં વાત કરો", "gu")])
def test_a_language_can_be_asked_for(words, lang):
    _, _, e = _call()
    r = e.handle(words)
    assert r.lang == lang == e.lang and "lang_ok" in e._last_keys


def test_asking_for_a_language_keeps_the_open_question():
    _, _, e = _call()
    e.handle("balance batao")
    e.handle("marathi madhe bola")
    assert e.awaiting == "auth" and e.lang == "mr" and "verify_again" in e._last_keys


def test_a_language_we_only_preview_is_not_promised():
    _, _, e = _call()
    e.handle("can you speak tamil")
    assert "lang_ok" not in e._last_keys and not e.ended


@pytest.mark.parametrize("answer, mode_asked", [("haan, credit card wala", True), ("credit card wala, permanent", False)])
def test_another_card_named_at_the_temporary_or_permanent_question_is_the_card_that_counts(answer, mode_asked):
    rt = Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and v.get("credit_card"))
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("Mera debit card kho gaya hai, block kar do")
    e.handle(c["debit_card"]["last4"])
    assert "permanent" in e.keypad(rt.sms_outbox[e.s.call_id]).text
    r = e.handle(answer)
    if mode_asked:
        assert r.move == "CLARIFY"
        r = e.handle("permanent")
    assert r.move == "CONFIRM" and c["credit_card"]["last4"] in r.text and c["debit_card"]["last4"] not in r.text and not e.actions
