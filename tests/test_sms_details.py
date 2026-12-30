"""Details by SMS: a caller can have the last answer sent to the registered number. The Policy Gate writes the message and
decides; the conversation can only ask. Every rule is checked through whole calls, not only on the sentence reader."""
from __future__ import annotations

import re
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from haanji import api
from haanji.dialogue.nlu import parse
from haanji.dialogue.templates import T
from haanji.gate import details
from haanji.gate.consent import Answer, classify
from haanji.kb import KnowledgeBase
from haanji.runtime import Runtime

LANGS = ("en", "hinglish", "hi", "mr", "gu")


def call(*lines, texts=True, pred=lambda c: True):
    """Play a call. "#" is the caller's four digits, "CODE" the one-time code on the keypad."""
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["debit_card"] and pred(c))
    e = rt.new_call(c["mobile"], texts=texts)
    e.greet()
    r = say(rt, e, c, *lines)
    return SimpleNamespace(rt=rt, e=e, c=c, r=r)


def say(rt, e, c, *lines):
    r = None
    for t in lines:
        r = e.keypad(rt.sms_outbox[e.s.call_id]) if t == "CODE" else e.handle(c["debit_card"]["last4"] if t == "#" else t)
    return r


def keys(r):
    return {p.key for p in r.parts}


def decisions(k, tool="send_sms"):
    return [e["payload"] for e in k.rt.ledger.events(k.e.s.call_id) if e["event"] == "gate_decision" and e["payload"]["tool"] == tool]


# ---------------------------------------------------------------- the list, then the message
@pytest.mark.parametrize("ask,yes", [
    ("show my recent transactions", "yes please"), ("mera last transaction batao", "haan"), ("पिछले लेनदेन बताइए", "हाँ"),
    ("माझे शेवटचे व्यवहार सांगा", "हो"), ("મારા વ્યવહાર બતાવો", "હા"),
])
def test_the_newest_payment_is_said_and_the_list_goes_by_sms_after_a_yes(ask, yes):
    k = call(ask, "#")
    assert k.e.awaiting == "sms_offer" and k.e.s.messages == () and k.r.text.count("₹") == 1
    lang = k.r.lang
    r = say(k.rt, k.e, k.c, yes)
    assert "sms_sent" in keys(r) and r.lang == lang                 # a one-word yes does not change the language
    body = k.e.s.messages[0]
    rows = body.split("\n")[1:]
    assert len(rows) == 5 and all("₹" in x for x in rows) and k.c["savings_accounts"][0]["account_number"][-4:] in body


@pytest.mark.parametrize("ask", ["mera last transaction batao", "mera balance SMS kar do"])
@pytest.mark.parametrize("which,words", [(0, "pehla wala"), (1, "doosra wala")])
def test_a_customer_with_two_accounts_gets_the_one_they_chose(ask, which, words):
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 2 and c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    say(rt, e, c, ask, "#")
    assert e.awaiting == "clarify" and e.s.messages == ()
    say(rt, e, c, words, *(["haan"] if "transaction" in ask else []))
    assert len(e.s.messages) == 1 and c["savings_accounts"][which]["account_number"][-4:] in e.s.messages[0]


def test_no_means_no_and_read_it_out_reads_it():
    k = call("mera last transaction batao", "#", "nahi")
    assert k.e.s.messages == () and k.e.awaiting is None
    k = call("mera last transaction batao", "#", "nahi, padh ke sunao")
    assert k.r.text.count("₹") == 3 and k.e.s.messages == ()


def test_a_number_the_caller_names_is_read_out():
    assert call("meri last 3 transactions batao", "#").r.text.count("₹") == 3


def test_the_offer_is_made_once():
    k = call("mera last transaction batao", "#", "nahi", "mera last transaction batao")
    assert k.e.awaiting != "sms_offer" and k.r.text.count("₹") == 3


def test_another_question_at_the_offer_is_answered():
    k = call("mera last transaction batao", "#", "mera balance batao")
    assert "balance" in keys(k.r) and k.e.s.messages == ()


# ---------------------------------------------------------------- on request
@pytest.mark.parametrize("ask,holds", [("mera balance batao", "₹"), ("mera last transaction batao", "₹")])
def test_the_last_answer_is_sent_on_request(ask, holds):
    k = call(ask, "#", "mujhe yeh SMS kar do")
    assert k.e.texted == k.e.s.messages[-1] and holds in k.e.texted and "sms_sent" in keys(k.r)


@pytest.mark.parametrize("pred,ask", [
    (lambda c: c["fd"], "meri FD batao"), (lambda c: c["loan"], "mere loan ki EMI kab hai"),
    (lambda c: c["credit_card"], "mera credit card ka bill batao"),
])
def test_deposits_loans_and_card_dues_can_be_sent(pred, ask):
    k = call(ask, "#", "iska message bhej dijiye", pred=pred)
    assert len(k.e.s.messages) == 1 and "₹" in k.e.s.messages[0]


def test_nothing_is_sent_about_a_product_the_customer_does_not_have():
    k = call("mera credit card ka bill batao", "#", "SMS kar do", pred=lambda c: not c["credit_card"])
    assert k.e.s.messages == () and "sms_what" in keys(k.r)


def test_meri_fd_is_the_callers_own_deposit():
    assert parse("meri FD batao").intent == parse("mera FD batao").intent == "fd_info"


def test_question_and_sms_in_one_sentence_wait_for_the_check():
    k = call("mera balance SMS kar do")
    assert k.e.awaiting == "auth" and k.e.s.messages == ()
    r = say(k.rt, k.e, k.c, "#")
    assert {"balance", "sms_sent"} <= keys(r) and len(k.e.s.messages) == 1


def test_product_details_need_no_check():
    k = call("FD ka rate kya hai", "details message kar do")
    assert len(k.e.s.messages) == 1 and int(k.e.s.tier) == 0


def test_the_receipt_of_a_card_block_has_its_reference():
    k = call("mera debit card block karo", "#", "CODE", "temporary", "haan", "iska SMS bhej do")
    ref = k.e.actions[0]["ref_id"]
    assert ref in k.e.s.messages[0]


def test_an_answer_that_cannot_be_sent_does_not_send_an_older_one():
    k = call("mera balance batao", "#", "mera password batao", "SMS kar do")
    assert k.e.s.messages == () and "sms_what" in keys(k.r)


# ---------------------------------------------------------------- what the gate refuses
@pytest.mark.parametrize("line", ["doosre number pe bhej do", "meri wife ko SMS kar do", "9876543210 par bhej do", "send it to another number",
                                  "दूसरे नंबर पर भेज दो", "दुसऱ्या नंबरवर पाठवा", "બીજા નંબર પર મોકલો"])
def test_never_to_another_number(line):
    k = call("mera balance batao", "#", line)
    assert k.e.s.messages == () and "sms_only" in keys(k.r)
    assert decisions(k)[-1]["reason"] == "only to the registered number"


def test_three_messages_and_no_more():
    k = call("mera balance batao", "#", *["SMS kar do"] * 4)
    assert len(k.e.s.messages) == 3 and "sms_limit" in keys(k.r) and decisions(k)[-1]["reason"] == "message limit reached"


def test_the_gate_itself_wants_the_check_for_account_details():
    k = call()
    for what in details.ACCOUNT_VIEWS:
        assert k.e.gate.send_sms(k.e.s, what, {}, "en").kind == "NEED_AUTH"
    assert k.e.gate.send_sms(k.e.s, "anything I like", {"text": "hello"}, "en").kind == "DENIED"
    assert k.e.s.messages == ()


def test_the_dialogue_cannot_supply_the_words_or_the_number():
    k = call("mera balance batao", "#")
    before = k.e.s.messages
    assert k.e.gate.send_sms(k.e.s, "get_balance", {"to": "9999999999"}, "en").kind == "DENIED"
    assert k.e.gate.send_sms(k.e.s, "receipt", {"ref_id": "BLK-1"}, "en").kind == "DENIED"      # nothing was done on this call
    assert k.e.s.messages == before


def test_nothing_is_sent_while_a_scam_is_suspected_or_the_call_is_locked():
    k = call("mera balance batao", "#")
    k.e.gate.hold(k.e.s)
    assert k.e.gate.send_sms(k.e.s, "get_balance", {}, "en").reason == "held: possible scam" and not k.e.can_text
    k.e.s.hold, k.e.s.locked = False, True
    assert k.e.gate.send_sms(k.e.s, "get_balance", {}, "en").kind == "DENIED"
    assert k.e.s.messages == ()


@pytest.mark.parametrize("line", ["SMS kar do", "haan aur SMS bhi kar do", "yes, text it to me", "एसएमएस कर दो", "મેસેજ કરી દો"])
def test_sms_is_never_a_yes_to_blocking_a_card(line):
    k = call("mera debit card block karo", "#", "CODE", "temporary", line)
    assert k.e.awaiting == "confirm" and k.e.actions == []
    r = say(k.rt, k.e, k.c, "haan")
    assert k.e.actions and "sms_sent" in keys(r)                    # the wish is kept: the receipt goes out after the real yes


def test_the_plain_word_rule_alone_would_have_taken_it_as_a_yes():
    assert classify("SMS kar do") is Answer.YES                     # why confirm() looks for an SMS wish first


def test_a_secret_is_never_sent():
    k = call("mera ATM pin SMS kar do")
    assert k.e.s.messages == () and "sms_sent" not in keys(k.r)


# ---------------------------------------------------------------- what a message may hold
def test_no_message_holds_a_link_a_code_or_a_full_number():
    kb = KnowledgeBase()
    for card in kb.cards:
        for lang in LANGS:
            assert details.allowed(details.compose("card", {"id": card["id"]}, lang, kb)), (card["id"], lang)
    for bad in ("see www.example.com", "https://x.y", "OTP 445566", "account 2123456789014521", "aapka code hai 4455"):
        assert not details.allowed(bad)


def test_numbers_and_addresses_inside_a_payment_are_cut():
    row = {"date": "2026-12-09", "type": "D", "amount": 100, "description": "UPI/9876543210/ravi.k@okaxis"}
    body = details.compose("get_transactions", {"account_last4": "0753", "transactions": [row]}, "en")
    assert "9876543210" not in body and "ravi" not in body and "xx3210" in body and details.allowed(body)


# ---------------------------------------------------------------- hearing it
@pytest.mark.parametrize("text", ["mere mobile par message kar dijiye", "please text this to me", "SMS par de do aur bhej do", "yeh sab SMS se bhejiye",
                                  "मेरे फ़ोन पर एसएमएस भेजिए", "मला याचा एसएमएस पाठवा", "મને એસએમએસ મોકલો"])
def test_wishes_for_a_message(text):
    assert details.read(text) == "send"


@pytest.mark.parametrize("text", ["mujhe SMS nahi mila", "bank se message aaya hai", "SMS alert band kar do", "papa ko 2000 rupaye bhej do", "card block kar do",
                                  "OTP phir se bhejo", "naya debit card bhej do", "एसएमएस नहीं आया", "मला एसएमएस आला", "send money to Ravi", "haan kar do"])
def test_other_sentences_about_messages_and_sending(text):
    assert details.read(text) is None


# ---------------------------------------------------------------- the phone line
def test_a_line_that_cannot_text_sends_nothing_and_claims_nothing():
    k = call("mera last transaction batao", "#", texts=False)
    assert k.r.text.count("₹") == 3 and k.e.awaiting != "sms_offer"       # as before: read out, no offer
    r = say(k.rt, k.e, k.c, "SMS kar do")
    assert "sms_off" in keys(r) and k.e.s.messages == () and decisions(k)[-1]["reason"] == "no messages from this line"


def phone(*lines, reach="+910000000000", pred=lambda c: True):
    """A phone call whose texts are caught instead of sent. "#" and "CODE" as in call()."""
    rt, out = Runtime.create(), []
    rt.sms_sender = lambda to, body: out.append((to, body))
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["debit_card"] and pred(c))
    e = rt.new_call(c["mobile"], texts="phone")
    rt.sms_route[e.s.call_id] = reach
    e.greet()
    r = say(rt, e, c, *lines)
    settle()
    return SimpleNamespace(rt=rt, e=e, c=c, r=r, out=out)


def settle():
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(timeout=1)


@pytest.mark.parametrize("ask,yes", [("mera last transaction batao", "haan"), ("पिछले लेनदेन बताइए", "हाँ"), ("माझे शेवटचे व्यवहार सांगा", "हो"),
                                     ("મારા વ્યવહાર બતાવો", "હા"), ("show my recent transactions", "yes")])
def test_a_phone_caller_gets_real_texts_that_each_fit_one_sms(ask, yes):
    k = phone(ask, "#", yes)
    assert k.out and {to for to, _ in k.out} == {"+910000000000"}
    texts = [b for _, b in k.out]
    assert all(len(b) <= details.PART and b.isascii() for b in texts)          # plain letters, one SMS each, also on a trial account
    whole = "\n".join(texts)
    assert "simulated bank" in texts[0] and whole.count("Rs.") == 5 and k.c["savings_accounts"][0]["account_number"][-4:] in whole
    assert [b[:3] for b in texts] == [f"{n}/{len(texts)}" for n in range(1, len(texts) + 1)]
    log = [e["payload"] for e in k.rt.ledger.events(k.e.s.call_id) if e["event"] == "sms_delivery"]
    assert [(x["status"], x["texts"]) for x in log] == [("sent", len(texts))] and "+91" not in str(log)


def test_every_card_can_be_texted_in_few_parts_without_losing_a_word():
    kb = KnowledgeBase()
    for card in kb.cards:
        for lang in LANGS:
            body = details.compose_plain("card", {"id": card["id"]}, lang, kb)
            got = details.parts(body)
            assert body.isascii() and len(got) <= 5 and all(len(p) <= details.PART for p in got)
            assert " ".join(re.sub(r"^\d/\d ", "", p) if len(got) > 1 else p for p in got).split() == body.split()


def test_a_payment_is_never_cut_in_two():
    rows = [{"date": f"2026-12-0{n}", "type": "D", "amount": 10000 + n, "description": "UPI/Paytm Recharge"} for n in range(1, 6)]
    body = details.compose_plain("get_transactions", {"account_last4": "0753", "transactions": rows}, "gu")
    lines = [x for p in details.parts(body) for x in re.sub(r"^\d/\d ", "", p).split("\n")]
    assert lines == body.split("\n") and lines[1] == "01 Dec -Rs.10,001 UPI/Paytm Recharge"


def test_the_switch_turns_real_texts_off(monkeypatch):
    monkeypatch.setenv("HAANJI_PHONE_DETAILS_SMS", "0")
    assert phone("FD ka rate kya hai", "SMS kar do").out == []


def test_a_web_call_never_sends_a_real_text():
    k, out = call(), []
    k.rt.sms_sender = lambda to, body: out.append(body)
    say(k.rt, k.e, k.c, "FD ka rate kya hai", "SMS kar do")
    settle()
    assert len(k.e.s.messages) == 1 and out == []


def test_a_failed_text_does_not_break_the_call_and_is_in_the_record():
    k = phone("FD ka rate kya hai")

    def down(to, body):
        raise ConnectionError("no network")
    k.rt.sms_sender = down
    assert "sms_sent" in keys(say(k.rt, k.e, k.c, "SMS kar do"))
    settle()
    assert [e["payload"]["status"] for e in k.rt.ledger.events(k.e.s.call_id) if e["event"] == "sms_delivery"] == ["failed: ConnectionError"]


@pytest.mark.parametrize("line,again", [("SMS nahi aaya", "haan"), ("abhi tak nahi aaya", "haan"), ("didn't get it", "yes"), ("एसएमएस नहीं आया", "हाँ")])
def test_a_text_that_did_not_arrive_is_sent_again_only_after_a_yes(line, again):
    k = phone("mera balance SMS kar do", "#", line)
    assert "sms_slow" in keys(k.r) and k.e.awaiting == "sms_offer" and len(k.e.s.messages) == 1
    say(k.rt, k.e, k.c, again)
    assert len(k.e.s.messages) == 2


@pytest.mark.parametrize("line", ["haan mil gaya", "SMS aa gaya", "got it", "मिल गया"])
def test_a_text_that_arrived_needs_no_more(line):
    k = phone("mera balance SMS kar do", "#", line)
    assert keys(k.r) <= {"anything_else"} and len(k.e.s.messages) == 1


@pytest.mark.parametrize("line", ["hmm", "pehla wala", "अं", "otp dobara bhejo"])
def test_an_unclear_answer_to_the_offer_is_asked_about_once(line):
    k = call("mera last transaction batao", "#", line)               # this line crashed the turn before
    assert "sms_ask" in keys(k.r) and k.e.awaiting == "sms_offer" and k.e.s.messages == ()
    say(k.rt, k.e, k.c, line)
    assert k.e.awaiting != "sms_offer" and k.e.s.messages == ()
    k = call("mera last transaction batao", "#", line, "haan")
    assert len(k.e.s.messages) == 1


# ---------------------------------------------------------------- the page and the record
def test_the_message_is_on_the_page_in_the_record_and_survives_another_server(monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "test-only")
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    monkeypatch.setattr(api, "rt", Runtime.create())
    monkeypatch.setattr(api, "_limit", lambda *a, **k: None)
    web, me = TestClient(api.app), "c" * 32
    r = web.post("/api/calls", json={"customer_index": 0, "me": me}).json()
    cid = r["call_id"]
    digits = web.get("/api/demo/customers").json()[0]["debit_card_last4_hint"]
    seen = []
    for t in ("mera debit card status batao", digits, "FD ka rate kya hai", "SMS kar do", "SMS kar do", "SMS kar do", "SMS kar do"):
        api.calls.clear()                                             # every turn on a server that has never seen the call
        r = web.post(f"/api/calls/{cid}/say", json={"text": t}, headers={"X-HaanJi-State": r["state"]}).json()
        seen.append((r["texted"], r["can_text"]))
    assert seen[2] == (None, True) and [bool(x[0]) for x in seen] == [False, False, False, True, True, True, False]
    assert seen[-1][1] is False                                       # the limit holds across servers too
    steps = web.get(f"/api/history/{cid}", headers={"X-HaanJi-Me": me}).json()["steps"]
    assert [s["text"] for s in steps if s["type"] == "sms"] == [x[0] for x in seen if x[0]]
    assert any(s["type"] == "check" and "three messages" in s["text"] for s in steps)


def test_every_sentence_exists_in_all_five_languages():
    for key in ("tx_latest", "sms_tx", "sms_offer", "sms_sent", "sms_only", "sms_there", "sms_ask", "sms_slow", "sms_again", "sms_what", "sms_limit", "sms_off"):
        assert set(LANGS) <= set(T[key]), key
        fields = {lang: set(re.findall(r"{(\w+)}", T[key][lang])) for lang in LANGS}
        assert len({frozenset(f) for f in fields.values()}) == 1, key


# ---------------------------------------------------------------- "aa": the Gujarati "this", written in Latin letters
@pytest.mark.parametrize("said", ["મને aa SMS કરી દો", "મને આ SMS કરી દો", "mane aa SMS karo", "aa mane message karo"])
def test_a_latin_aa_is_only_a_small_word(said):
    assert details.read(said) == "send" and details.rest(said) == ""


@pytest.mark.parametrize("said", ["SMS aa gaya", "message aa gaya kya", "SMS nahi aaya"])
def test_it_came_is_still_not_a_request(said):
    assert details.read(said) is None


def test_the_last_payment_goes_by_sms_after_a_latin_aa():
    k = call("મારા વ્યવહાર બતાવો", "#", "મને aa SMS કરી દો")
    assert "sms_sent" in keys(k.r) and k.e.s.messages and k.r.lang == "gu"
