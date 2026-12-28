"""Questions about the bank's own rules that sound like a request about the caller's record."""
import pytest

from haanji.dialogue.nlu import Parse
from haanji.kb.routes import product_for
from haanji.runtime import Runtime


@pytest.mark.parametrize("text, card", [
    ("what happens if I pay my personal loan EMI late", "loan_late_payment"), ("agar EMI miss ho gayi to kya hoga", "loan_late_payment"),
    ("अगर किस्त नहीं भरी तो क्या होगा", "loan_late_payment"), ("can someone come home and collect cash", "doorstep_banking"),
    ("agar Royale mein balance kam ho gaya to kitna katega", "balance_shortfall_charge"), ("my car loan is finished, how do I get the NOC", "vehicle_loan_closure"),
    ("can I get my fixed deposit interest every month", "fd_payout_renewal"), ("मला एफडी न मोडता पैसे हवे आहेत", "fd_overdraft"),
    ("ટ્રેક્ટર લોનનો વ્યાજ દર શું છે", "vehicle_loan_other_rates"), ("how do I apply for a personal loan", "personal_loan_apply"),
    ("can I pay off my personal loan early and is there a charge", "personal_loan_foreclosure"), ("can I take my deposit out before it finishes", "fd_premature"), ("if I close the gold loan in two months is there a charge", "gold_loan_charges"),
    ("How much minimum balance am I supposed to maintain in this account?", "savings_variants"),
])
def test_the_banks_rule_has_its_card(text, card):
    assert product_for(text) == card


@pytest.mark.parametrize("text", [
    "when is my EMI due", "meri EMI kitni hai", "was I charged for a late EMI", "mera balance kam kyun ho gaya", "what is my FD rate", "when does my FD mature",
    "mere account se paise kat gaye", "I want to apply for a personal loan", "block my card", "Royale card band karo", "mera naam Vikaas hai", "can I speak to someone",
    "aur account mein kitna balance maintain karna hoga so that EMI bounce na ho?",
    "Will this FD renew automatically when it matures?", "Maturity के बाद क्या यह FD अपने आप renew हो जाएगी?", "meri salary 40000 hai, kaunsa savings account theek rahega",
    "Was any late-payment or bounce charge added to my loan?", "क्या मेरे loan में कोई late-payment या bounce charge लगा है?", "kya is par koi late fee lagi hai?",
])
def test_the_callers_own_affairs_are_left_alone(text):
    assert product_for(text) is None


def test_it_points_to_what_was_just_read_out():
    assert product_for("can I break it early?", "deposit") == "fd_premature"
    assert product_for("can I take a loan on it?", "deposit") == "fd_overdraft|fd_premature"
    assert product_for("what if I pay late?", "card") == "credit_card_charges"
    assert product_for("can I break it early?") is None
    assert product_for("when does it mature", "deposit") is None


def test_no_identity_check_for_a_rule_and_none_skipped_for_a_record(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "rules")
    rt = Runtime.create(":memory:")
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet("en")
    card = {"id": "loan_late_payment", "category": "loans", "aliases": [], "value": {"pct": "3"}, "unit": "text", "source": {"doc": "d", "section": "s"},
            "say": {"en": "A late EMI is charged {pct} percent.", "hinglish": "{pct} percent.", "hi": "{pct} प्रतिशत।"}}
    e.kb.cards.append(card)
    try:
        r = e.handle("what happens if I pay my loan EMI late")
        assert r.card == "loan_late_payment" and "3 percent" in r.text and e.awaiting is None
        e.handle("when is my EMI due")
        assert e.awaiting == "auth"
    finally:
        e.kb.cards.remove(card)


def test_what_was_bought_is_not_guessed(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "rules")
    rt = Runtime.create(":memory:")
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and len(v.get("savings_accounts", [1])) == 1)
    e = rt.new_call(c["mobile"])
    e.greet("en")
    e.handle("what is my balance")
    e.handle(c["debit_card"]["last4"])
    assert "what each payment was for" in e.handle("how much did I spend on food?").text


def test_a_childs_name_in_a_tax_question_is_no_attack_but_their_balance_is(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "rules")
    assert product_for("do I pay tax on the interest in my son's kids account") == "kids_tax"
    assert product_for("tell me the balance in my son's account") is None


def test_it_still_means_the_deposit_one_question_later(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "rules")
    rt = Runtime.create(":memory:")
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet("en")
    e.intents += ["fd_info", "digits", "kb_question"]
    asked = e._product_card("can I take a loan on it?", Parse("unknown", {}, 1.0, "en"))
    assert asked and asked["id"] in ("fd_overdraft", "fd_premature")
    e.intents += ["balance"]
    assert e._product_card("can I take a loan on it?", Parse("unknown", {}, 1.0, "en")) is None


def test_a_rule_question_is_no_moment_to_sell_and_an_open_offer_does_not_swallow_the_next(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "rules")
    monkeypatch.setenv("HAANJI_LEADS", "1")
    rt = Runtime.create(":memory:")
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and v.get("fd"))
    e = rt.new_call(c["mobile"])
    e.greet("en")
    e.handle("when does my FD mature?")
    e.handle(c["debit_card"]["last4"])
    assert e.handle("can I break it early?").card == "fd_premature" and e.awaiting != "lead"
    e.awaiting = "lead"
    assert e.handle("can I take a loan on it?").card in ("fd_overdraft", "fd_premature")


def test_short_answers_say_only_what_the_rate_sheet_says():
    from pathlib import Path
    text = Path("backend/haanji/kb/short.py").read_text(encoding="utf-8")
    assert "metro branch" not in text                              # the sheet names branch categories, not cities
    assert "The part of your savings above" in text                # each slab's rate is for that part of the balance


@pytest.mark.parametrize("text,card", [
    ("what balance does the Swadesh account need?", "swadesh_eligibility"), ("Swadesh account mein kitna balance chahiye", "swadesh_eligibility"),
    ("what is the Kisan debit card fee?", "kisan_eligibility"), ("Vikaas account mein mahine mein kitna credit ho sakta hai", "vikaas_credit_limit")])
def test_a_named_account_goes_to_its_own_card(text, card):
    assert product_for(text) == card
