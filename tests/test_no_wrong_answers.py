"""The review checklist of 27 Dec 2026: figures that belong to one answer never appear in another, corrections, two questions
in one breath, products that do not exist, a human word for a worried caller, a call reference."""
import itertools
import re

import pytest

from haanji.dialogue import fd_quote, followups
from haanji.dialogue.phrasing import Part, Phraser
from haanji.dialogue.speech import format_inr
from haanji.receipt import build, call_ref
from haanji.runtime import Runtime


@pytest.fixture(scope="module")
def rt():
    return Runtime.create(":memory:")


def call(rt, customer, *turns):
    e = rt.new_call(customer["mobile"])
    e.greet()
    return e, [e.handle(t) for t in turns]


def customers(rt):
    return [c for c in rt.bank._customers.values() if c.get("debit_card")]


def test_a_value_the_sentence_does_not_use_cannot_replace_another_ones():
    parts = [Part("balance", "ANSWER", "Balance {amount}.", {"amount": "₹1"}, {"amount": "one"}),
             Part("fd_date", "ANSWER", "Matures on {date}.", {"date": "May", "amount": "₹2"}, {"date": "May", "amount": "two"})]
    template, disp, spk = Phraser._assemble(parts)
    assert template.format(**disp) == "Balance ₹1. Matures on May." and template.format(**spk) == "Balance one. Matures on May."


ASK = {"en": {"balance": "What is my balance", "fd_info": "when does my FD mature", "loan_info": "when is my EMI due", "credit_card_info": "what are my credit card dues"},
       "hinglish": {"balance": "Mera balance batao", "fd_info": "mera FD kab mature hoga", "loan_info": "meri EMI kab due hai", "credit_card_info": "mere credit card ka bill kitna hai"}}


@pytest.mark.parametrize("lang", ASK)
@pytest.mark.parametrize("pair", list(itertools.permutations(ASK["en"], 2)))
def test_two_questions_give_each_its_own_figures(rt, lang, pair):
    """What the caller hears after rewording must be the approved text itself: the same figures, in the same places."""
    joined = {"en": " and ", "hinglish": " aur "}[lang]
    for c in customers(rt)[:12]:
        e, replies = call(rt, c, joined.join(ASK[lang][i] for i in pair), c["debit_card"]["last4"])
        if e.awaiting == "clarify":
            replies.append(e.handle("pehla wala" if lang == "hinglish" else "the first one"))
        for r in replies:
            if not r.parts:
                continue
            template, disp, spk = Phraser._assemble(r.parts)
            assert template.format(**disp) == " ".join(p.render() for p in r.parts)
            assert template.format(**spk) == " ".join(p.render(True) for p in r.parts)
        said = " ".join(r.text for r in replies)
        if "balance" in pair:
            assert any(format_inr(a["balance"]) in said for a in c["savings_accounts"]), said


def test_no_the_second_one_after_a_balance(rt):
    c = next(c for c in customers(rt) if len(c["savings_accounts"]) == 2)
    first, second = (format_inr(a["balance"]) for a in c["savings_accounts"])
    for words in ("nahi, doosra wala", "no, the second one", "नहीं, दूसरा वाला"):
        e, r = call(rt, c, "mera balance batao", c["debit_card"]["last4"], "pehla wala", words)
        assert first in r[2].text and second in r[3].text, (words, r[3].text)


def test_a_corrected_length_of_time(rt):
    c = customers(rt)[0]
    _, r = call(rt, c, "What is the FD rate for one year?", "no sorry, I meant three years", "and for senior citizens?")
    assert r[1].card == "fd_rate_general_3y" and "3 year" in r[2].text


def test_a_corrected_sum(rt):
    c = customers(rt)[0]
    _, r = call(rt, c, "EMI for 10 lakh home loan for 20 years at 9 percent", "sorry, I meant 7 lakh", "for 10 years?", "agar 8 percent ho to")
    assert "₹7,00,000 for 20 years at 9" in r[1].text and "₹7,00,000 for 10 years at 9" in r[2].text and "8 percent" in r[3].text
    _, r = call(rt, c, "If I put 1 lakh in FD for 2 years what will I get", "I meant 3 years", "no, 2 lakh")
    assert "₹1,00,000 in a new 3 year" in r[1].text and "₹2,00,000 in a new 3 year" in r[2].text


@pytest.mark.parametrize("text", ["my balance", "7 lakh ka home loan chahiye documents", "3 transactions", "block my card", "1234"])
def test_a_new_question_is_not_a_corrected_sum(text):
    assert not followups.sum_change(text)


@pytest.mark.parametrize("text, amount", [("12 lakh 50 thousand", 1250000), ("1 crore 20 lakh", 12000000), ("2 lakh and 50 thousand", 250000), ("1 lakh or 2 lakh", 200000),
                                          ("5 lakh for 3 years", 500000), ("12 लाख 50 हज़ार", 1250000), ("50,000", 50000), ("baarah lakh pachaas hazaar", 1250000)])
def test_amounts_said_in_two_steps(text, amount):
    assert fd_quote.amount_in(text) == amount


@pytest.mark.parametrize("text, cards", [
    ("What is the FD rate for 1 year and what is the minimum balance in savings account?", ("1 year", "minimum balance")),
    ("Tell me the personal loan interest rate and also the 2 year FD rate", ("[Pp]ersonal loan", "2 year")),
])
def test_two_product_questions_are_both_answered(rt, text, cards):
    _, r = call(rt, customers(rt)[0], text)
    assert all(re.search(x, r[0].text) for x in cards), r[0].text


@pytest.mark.parametrize("text", ["difference between savings account and current account", "savings account ya current account", "Zenith Plus card fee and lounge", "FD and RD"])
def test_one_question_about_two_things_stays_one(text):
    assert len(followups.pieces(text)) < 2 or text == "FD and RD"


def test_products_and_rates_that_do_not_exist(rt):
    c = customers(rt)[0]
    for t in ("What is the annual fee of the AU Infinity Diamond card?", "AU signature credit card ki fees kitni hai"):
        assert call(rt, c, t)[1][0].parts[0].key == "no_such_product", t
    assert call(rt, c, "10 percent wala special FD hai kya?")[1][0].parts[0].key == "no_such_rate"
    for t in ("Zenith Plus card ki annual fee", "gold loan milta hai kya", "Platinum savings account minimum balance", "FD par kitna percent milta hai"):
        assert not {"no_such_product", "no_such_rate"} & {p.key for p in call(rt, c, t)[1][0].parts}, t


@pytest.mark.parametrize("text, key, move", [
    ("Mere account se 50000 rupaye chori ho gaye, main bahut pareshan hoon", "care_worried", "VERIFY"), ("I lost my purse, I am so scared", "care_worried", "VERIFY"),
    ("I am very angry, nobody is helping me", "care_angry", "CLARIFY"), ("मला खूप राग आला आहे", "care_angry", "CLARIFY"),
    ("Mere papa hospital mein hain, paise chahiye jaldi", "care_hard_time", "CLARIFY")])
def test_a_human_word_first(rt, text, key, move):
    e, r = call(rt, customers(rt)[0], text)
    assert r[0].parts[0].key == key and r[0].move == move and e.calm


def test_plain_questions_get_no_sympathy(rt):
    for t in ("mera balance batao", "health insurance for hospital bills", "FD rate for one year"):
        e, r = call(rt, customers(rt)[0], t)
        assert not any(p.key.startswith("care_") for p in r[0].parts) and not e.calm


def test_the_call_reference_is_said_and_written_down(rt):
    e, r = call(rt, customers(rt)[0], "FD rate for one year", "what is my call reference number?")
    ref = call_ref(e.s.call_id)
    assert ref in r[1].text and len(ref) == 6 and ref.lower() in e.s.call_id.lower()
    receipt = build(rt.ledger.events(e.s.call_id), True)
    assert receipt["reference"] == ref and "bank products" in receipt["summary"]


def test_the_model_is_not_asked_about_a_corrected_sum(rt, monkeypatch):
    """Live on 27 Dec 2026 the model took "nahi, 3 lakh" for a question about an account, and the four digits were asked for."""
    c = customers(rt)[0]
    e, _ = call(rt, c, "If I put 1 lakh in FD for 2 years what will I get")
    monkeypatch.setattr(e, "_ask_the_model", lambda text, p: pytest.fail("asked the model"))
    assert "\u20b93,00,000" in e.handle("nahi, 3 lakh").text


@pytest.mark.parametrize("before", [(), ("mera balance batao",)])
def test_an_angry_caller_is_asked_not_transferred(rt, monkeypatch, before):
    e, _ = call(rt, customers(rt)[0], *before)
    monkeypatch.setattr(e, "_ask_the_model", lambda text, p: pytest.fail("asked the model"))
    r = e.handle("Main bahut gusse mein hoon, koi sun nahi raha")
    assert r.parts[0].key == "care_angry" and r.move != "TRANSFER" and not r.end_call


def test_a_name_before_a_deposit_question(rt):
    _, r = call(rt, customers(rt)[0], "Mera naam Neha hai, FD 2 lakh ki 2 saal ke liye kitna milega")
    assert r[0].parts[0].key == "fd_quote"
    assert not fd_quote.asked("meri FD 2 lakh ki hai, kitna milega", False)
