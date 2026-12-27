""""5000 nahi, 500 bola tha", and "where does my money go", which used to get "please say that again" and one payment."""
import pytest

from haanji.dialogue.followups import put_right, sum_change
from haanji.dialogue.nlu import parse, tx_filters
from haanji.runtime import Runtime


@pytest.mark.parametrize("text, amount", [
    ("5000 nahi, 500 bola tha", 500), ("nahi 50000 bola tha", 50000), ("20 lakh nahi, 25 lakh bola tha", 2500000), ("not 5000, I said 500", 500),
    ("5 lakh not 2 lakh", 500000), ("5000 नहीं, 500 बोला था", 500), ("5000 नाही, 500 म्हटलं", 500), ("5000 નહીં, 500 કહ્યું", 500), ("5000 rupaye nahi 8000 rupaye", 8000)])
def test_the_figure_that_was_heard_wrongly_is_dropped(text, amount):
    assert sum_change(text) == {"amount": amount}


def test_a_wrong_time_is_put_right_too():
    assert sum_change("do saal nahi teen saal") == {"years": 3}


@pytest.mark.parametrize("text", ["card block nahi, balance batao", "nahi", "4861", "mujhe 2 card nahi chahiye", "debit card nahi credit card", "paisa nahi aaya"])
def test_other_sentences_are_no_correction_of_a_sum(text):
    assert put_right(text) is None and "amount" not in sum_change(text)


def call(*texts):
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    for t in texts:
        r = e.handle(c["debit_card"]["last4"] if t == "DIGITS" else t)
    rows = rt.bank.transactions(c["cif_id"], c["savings_accounts"][0]["account_number"], n=None)
    return e, r, rows


def test_a_deposit_sum_is_done_again_with_the_right_amount():
    _, r, _ = call("5000 ki FD par ek saal mein kitna milega", "5000 nahi, 500 bola tha")
    assert "₹500 " in r.text and "₹5,000" not in r.text


@pytest.mark.parametrize("before", [("DIGITS",), ()])
def test_a_payment_question_keeps_its_correction_before_and_after_the_check(before):
    e, r, _ = call("mere 1000 se upar ke transactions dikhao", *before, "1000 nahi, 5000 bola tha", *(() if before else ("DIGITS",)))
    assert "₹5,000" in r.text and "₹1,000 " not in r.text and e.s.auth_failures == 0


@pytest.mark.parametrize("text, way", [
    ("kis cheez par sabse zyada kharch karta hoon", "kinds"), ("where am I spending the most money", "kinds"), ("मेरा सबसे ज़्यादा खर्च कहाँ होता है", "kinds"),
    ("माझा सर्वात जास्त खर्च कुठे होतो", "kinds"), ("મારો સૌથી વધુ ખર્ચ ક્યાં થાય છે", "kinds"), ("pichle mahine se zyada kharch hua kya", "months")])
def test_spending_questions_are_understood(text, way):
    assert parse(text).intent == "transactions" and tx_filters(text)["spending"] == way


@pytest.mark.parametrize("text", ["how much did I spend on upi", "sabse bada transaction", "mere last 5 transactions", "kharche ke liye loan chahiye"])
def test_other_payment_questions_stay_as_they_were(text):
    assert "spending" not in tx_filters(text)


def test_spending_is_added_up_from_the_banks_own_records_and_only_after_the_check():
    e, r, _ = call("kis cheez par sabse zyada kharch karta hoon")
    assert r.move == "VERIFY" and "₹" not in r.text
    from haanji.dialogue.speech import format_inr
    _, r, rows = call("kis cheez par sabse zyada kharch karta hoon", "DIGITS")
    spent = [t for t in rows if t["type"] == "D"]
    kinds = {}
    for t in spent:
        kinds[t["description"]] = kinds.get(t["description"], 0) + t["amount"]
    top = max(kinds, key=kinds.get)
    assert format_inr(round(sum(t["amount"] for t in spent), 2)) in r.text and top in r.text and format_inr(round(kinds[top], 2)) in r.text


def test_asking_for_the_spending_answer_by_sms_does_not_break_the_call():
    _, r, _ = call("kis cheez par sabse zyada kharch karta hoon", "DIGITS", "sms kar do")
    assert r.text and not r.end_call


@pytest.mark.parametrize("text, lang", [
    ("main senior citizen hoon, dheere boliye", "hinglish"), ("I am a senior citizen, please speak slowly", "en"), ("मैं सीनियर सिटीजन हूँ, धीरे बोलिए", "hi"),
    ("मी ज्येष्ठ नागरिक आहे, हळू बोला", "mr"), ("હું સિનિયર સિટીઝન છું, ધીમે બોલો", "gu")])
def test_an_older_caller_who_asks_for_slower_speech_is_answered_not_greeted_again(text, lang):
    e, r, _ = call(text)
    assert e.slow and r.lang == lang and "AU" not in r.text


def test_slower_while_a_question_is_open_still_repeats_that_question():
    e, r, _ = call("mera balance batao", "dheere boliye")
    assert e.slow and e.awaiting == "auth" and "digit" in r.text
