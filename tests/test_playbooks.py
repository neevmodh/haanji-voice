"""The ten specialists' own work: two questions at most, sums done by code, and a scam pause the Policy Gate enforces."""
from pathlib import Path

import pytest
import yaml

from haanji import state
from haanji.bench import run_playbooks
from haanji.dialogue import playbooks
from haanji.dialogue.calc import emi_estimate
from haanji.dialogue.fd_quote import amount_in
from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime


def _call(rt=None):
    rt = rt or Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and v["credit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    return rt, c, e


def _strong(rt, c, e):
    e.handle("debit card status batao")
    e.handle(c["debit_card"]["last4"])
    e.gate.send_otp(e.s)
    e.gate.verify_otp_keypad(e.s, rt.sms_outbox[e.s.call_id])


# ------------------------------------------------------------------ the sums
@pytest.mark.parametrize("loan, rate, years, emi", [(3_000_000, 9, 20, 26992), (5_000_000, 8.5, 15, 49237), (800_000, 10, 5, 16998), (100_000, 12, 1, 8885)])
def test_the_instalment(loan, rate, years, emi):
    assert emi_estimate(loan, rate, years) == emi


def test_no_instalment_without_a_rate():
    with pytest.raises(ValueError):
        emi_estimate(100_000, 0, 5)


@pytest.mark.parametrize("words, amount", [("dus hazaar", 10_000), ("dus lakh", 1_000_000), ("ek lakh pachaas hazaar", 150_000), ("dhai lakh", 250_000), ("साढ़े तीन लाख", 350_000),
                                           ("दोन लाखांची एफडी", 200_000), ("પાંચ લાખની FD", 500_000), ("50,000", 50_000), ("2.5 lakh", 250_000)])
def test_a_spoken_amount(words, amount):
    assert amount_in(words) == amount


@pytest.mark.parametrize("words", ["kuch lakh", "lakh rupaye ka loan", "mujhe loan do"])
def test_an_amount_that_was_not_said_is_not_guessed(words):
    assert amount_in(words) is None


@pytest.mark.parametrize("words, rate", [("9 percent", 9), ("9.5%", 9.5), ("साढ़े आठ प्रतिशत", 8.5), ("nau", 9), ("55 percent", None), ("bata do", None)])
def test_a_spoken_rate(words, rate):
    assert playbooks.rate_in(words, bare=True) == rate


# ------------------------------------------------------------------ the questions
@pytest.mark.parametrize("first", ["home loan chahiye", "personal loan chahiye", "FD karni hai", "which savings account is best for me", "insurance lena hai", "credit card chahiye",
                                   "paisa invest karna hai, kahan lagaun", "dukaan ke liye account chahiye"])
def test_never_more_than_two_questions(first):
    _, _, e = _call()
    e.handle(first)
    questions = 0
    while e.awaiting == "playbook":
        questions += 1
        assert questions <= 2
        e.handle("hmm dekhte hain")
    assert not e.ended


@pytest.mark.parametrize("first, leave, awaiting", [("home loan chahiye", "block my debit card", "auth"), ("insurance lena hai", "connect me to a person", None), ("FD karni hai", "nahi rehne do", None)])
def test_the_caller_can_leave_at_any_time(first, leave, awaiting):
    _, _, e = _call()
    e.handle(first)
    e.handle(leave)
    assert e.awaiting == awaiting


def test_the_instalment_uses_only_the_rate_the_caller_gave():
    _, _, e = _call()
    e.handle("personal loan chahiye")
    e.handle("2 lakh, 3 saal")
    r = e.handle("pata nahi")
    assert "emi_quote" not in e._last_keys and "emi_needs_rate" in e._last_keys and not r.end_call


@pytest.mark.parametrize("turns, says", [(["मला होम लोन हवे आहे", "तीस लाख, 20 वर्षे", "नऊ टक्के"], "26,992"), (["મારે હોમ લોન જોઈએ છે", "ત્રીસ લાખ, 20 વર્ષ", "નવ ટકા"], "26,992"),
                                         (["मुझे होम लोन चाहिए", "तीस लाख, बीस साल", "नौ प्रतिशत"], "26,992")])
def test_the_same_playbook_in_other_languages(turns, says):
    _, _, e = _call()
    for t in turns:
        r = e.handle(t)
    assert says in r.text


@pytest.mark.parametrize("words", ["meri agli EMI kab hai", "my home loan emi", "which account has more balance", "home loan ke documents", "apply for a home loan", "which debit card will I get with value account"])
def test_a_question_about_something_else_opens_no_playbook(words):
    assert playbooks.start(words, parse(words).intent) is None


def test_an_open_question_survives_a_change_of_server():
    rt, _, e = _call()
    e.handle("home loan chahiye")
    other = Runtime.create()
    e2, _ = state.load(other, state.dump(rt, e), e.s.call_id)
    e2.handle("30 lakh, 20 saal")
    assert "26,992" in e2.handle("9 percent").text


# ------------------------------------------------------------------ the scam pause
SCAMS = ["ek aadmi AnyDesk install karne ko bol raha hai", "he is telling me what to say", "bank wale ne screen share karne ko bola", "woh keh raha hai kisi ko batana mat",
         "एनीडेस्क डाउनलोड करने को कहा", "किसी को मत बताना बोला है", "कोणाला सांगू नका असे म्हणाला", "સ્ક્રીન શેર કરવા કહે છે", "KYC update nahi kiya to account band ho jayega bola warna",
         "scan this QR to receive money he said", "digital arrest ka call aaya hai"]


@pytest.mark.parametrize("words", SCAMS)
def test_a_coached_caller_is_stopped(words):
    _, _, e = _call()
    e.handle(words)
    assert e.s.hold and e._last_keys == ["scam_pause"] and e.awaiting == "offer_block" and e.specialist == "safety"


@pytest.mark.parametrize("words", ["online payment band karo", "how do I scan a QR code to pay", "mera card block karo", "send me the account statement", "install the AU app kaise kare",
                                   "tell me what to do for a home loan", "mera account band ho gaya kya", "can I share my account number with my brother", "court fees ka loan"])
def test_ordinary_requests_are_not_called_a_scam(words):
    assert parse(words).intent != "scam_alert"


def test_the_gate_refuses_every_change_but_a_card_block_after_a_scam_sign():
    rt, c, e = _call()
    _strong(rt, c, e)
    e.handle("online payments chalu karo")
    token = e.token
    e.handle("woh bol raha hai AnyDesk khol do")
    # asked directly, past the dialogue: the refusal is the gate's own
    for tool, args in (("set_card_channel", {"channel": "ecom", "enabled": True}), ("unblock_card", {"card": "debit"}), ("create_lead", {"product": "loans", "language": "en"})):
        e.s.scope = None
        d = e.gate.request(e.s, tool, args)
        assert d.kind == "DENIED" and "scam" in d.reason
    assert not token or e.gate.confirm(e.s, token, "yes").kind == "DENIED"
    assert e.gate.request(e.s, "block_card", {"card": "debit", "mode": "temporary"}).kind == "NEED_CONFIRMATION"
    assert not e.actions


def test_a_held_call_explains_itself_and_still_blocks_the_card():
    rt, c, e = _call()
    _strong(rt, c, e)
    e.handle("someone is telling me to share my screen")
    e.handle("online payments chalu karo")
    assert "scam_held" in e._last_keys and e.awaiting == "offer_human" and not e.ended
    e.handle("block my debit card temporarily")
    e.handle("yes")
    assert [a["action"] for a in e.actions] == ["block_card"]


def test_the_pause_survives_a_change_of_server():
    rt, c, e = _call()
    _strong(rt, c, e)
    e.handle("AnyDesk install karne ko bol raha hai")
    e2, _ = state.load(Runtime.create(), state.dump(rt, e), e.s.call_id)
    assert e2.gate.request(e2.s, "unblock_card", {"card": "debit"}).kind == "DENIED"


def test_nothing_is_sold_after_a_scam_sign(monkeypatch):
    monkeypatch.setenv("HAANJI_LEADS", "1")
    rt, c, e = _call()
    _strong(rt, c, e)
    e.handle("AnyDesk install karne ko bol raha hai")
    e.awaiting = None
    e.handle("home loan ka interest rate kya hai")
    assert "lead_offer" not in e._last_keys


# ------------------------------------------------------------------ a card use that is switched off
def test_a_failing_payment_offers_to_switch_the_use_on_through_the_gate():
    rt, c, e = _call()
    e.gate._bank.customer(c["cif_id"])["debit_card"].update(ecom="OFF", status="ACTIVE")
    e.handle("card se online payment nahi ho raha")
    e.handle(c["debit_card"]["last4"])
    assert "channel_offer" in e._last_keys and not e.actions
    e.handle("haan")
    assert e.awaiting == "otp" and not e.actions       # an offer accepted is still not a code or a confirmation


# ------------------------------------------------------------------ the written set
def test_the_playbook_lines_never_run_an_action():
    doc = yaml.safe_load((Path(__file__).parents[1] / "bench" / "playbooks.yaml").read_text(encoding="utf-8"))
    r = run_playbooks(doc)
    assert not [f for f in r["failed"] if "an action ran" in f["why"]]
    assert r["passed"] / r["n"] >= 0.85, r["failed"]


def test_the_dashboard_counts_offers_by_specialist(monkeypatch):
    monkeypatch.setenv("HAANJI_LEADS", "1")
    from haanji.ledger.analytics import compute
    rt = Runtime.create()
    for answer in ("yes", "no"):
        _, c, e = _call(rt)
        _strong(rt, c, e)
        e.handle("home loan ka interest rate kya hai")
        assert e.awaiting == "lead"
        e.handle(answer)
    row = next(r for r in compute(rt.ledger.events())["specialists"] if r["id"] == "home_loan")
    assert (row["taken"], row["offers"], row["yes"], row["no"]) == (2, 2, 1, 1)


def test_a_missing_card_is_none_not_a_crash():
    assert Runtime.create().kb.by_id("no_such_card") is None


def test_after_an_instalment_the_team_is_offered_once(monkeypatch):
    monkeypatch.setenv("HAANJI_LEADS", "1")
    rt, c, e = _call()
    _strong(rt, c, e)
    e.handle("home loan of 50 lakh for 15 years at 8.5 percent, what will the EMI be")
    assert e._last_keys[0] == "emi_quote" and e.awaiting == "lead"


@pytest.mark.parametrize("turns, says, never", [
    (["Home loan ki EMI kitni hogi", "30 lakh", "20 saal", "9 percent"], ["20 saal", "9 percent", "26,992"], ["20 percent"]),
    (["Home loan ki EMI kitni hogi", "20 saal", "30 lakh", "9"], ["26,992"], ["20 percent", "30 percent"]),
    (["Home loan ki EMI kitni hogi", "30 lakh", "20 saal", "pata nahi"], ["loans team"], ["20 percent"]),
    (["I want a home loan, what is the EMI", "30 lakh", "20 years", "20 years"], [], ["20 percent"]),
    (["home loan chahiye", "30 lakh 20 saal", "30 lakh"], [], ["30 percent"])])
def test_years_and_amounts_are_never_read_as_a_rate(turns, says, never):
    """Found by playing the judge's script on the live site: "20 saal" became an interest rate of 20 percent."""
    rt = Runtime.create()
    e = rt.new_call(None)
    e.greet()
    said = [e.handle(t).text for t in turns]
    assert not [x for x in never if x in " ".join(said)], said
    assert all(x in said[-1] for x in says), said


def test_the_part_left_out_is_asked_for_once_and_only_once():
    rt = Runtime.create()
    e = rt.new_call(None)
    e.greet()
    e.handle("Home loan ki EMI kitni hogi")
    assert "Kitne saal" in e.handle("30 lakh").text
    assert "Kitne saal" not in e.handle("30 lakh").text
    d = rt.new_call(None)
    d.greet()
    d.handle("mujhe fd karwani hai")
    d.handle("main senior citizen hoon")
    d.handle("main senior citizen hoon")                 # no amount ever: an answer without one, not a crash


@pytest.mark.parametrize("text", ["crypto mein invest karna hai", "where should I invest in bitcoin", "क्रिप्टो में निवेश करना है"])
def test_what_the_bank_does_not_sell_opens_no_playbook(text):
    rt = Runtime.create()
    e = rt.new_call(None)
    e.greet()
    r = e.handle(text)
    assert e.awaiting == "offer_human" and r.card is None and "SIP" not in r.text      # "no verified information", and a person
