"""Questions written blind on 25 December 2026, before any fix, that HaanJi got wrong. The sentences are our own; the answers are
checked against the sample cards, so nothing here needs the bank's private files."""
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.dialogue import playbooks
from haanji.dialogue.nlu import not_a_block_request, parse
from haanji.dialogue.phrasing import Phraser
from haanji.gate import input_guard
from haanji.kb import KnowledgeBase, routes
from haanji.ledger import CallLedger
from haanji.runtime import Runtime


@pytest.fixture()
def call():
    bank = SimulatedCoreBanking.load()
    customer = next(c for c in bank._customers.values() if c.get("debit_card") and c.get("credit_card"))
    e = Runtime(bank, KnowledgeBase(), CallLedger(":memory:")).new_call(customer["mobile"])
    e.greet()
    return e


@pytest.mark.parametrize("text", [
    "don't block my card, I found it", "please do not block the card", "card block mat karna, bas status batao", "card abhi block nahi karna hai",
    "cancel, I don't want to block anything", "कार्ड ब्लॉक मत करो", "कार्ड ब्लॉक करू नका", "કાર્ડ બ્લોક ન કરો", "card band mat karo abhi",
    "I changed my mind, leave my card as it is", "hold off on blocking, let me check my bag first", "card khoya nahi hai, mil gaya"])
def test_a_caller_who_says_not_to_block_is_never_sent_a_code(call, text):
    r = call.handle(text)
    assert not (call.pending and call.pending["intent"] in ("block_card", "unblock_card")), r.text
    assert call.awaiting != "otp"


@pytest.mark.parametrize("text", ["what happens if I block my card permanently?", "agar main card block karu to kya hoga"])
def test_asking_what_a_block_does_is_not_a_block(call, text):
    r = call.handle(text)
    assert r.move == "ANSWER" and call.pending is None and "permanent" in r.text.lower()


@pytest.mark.parametrize("text", ["block my card", "mera card block karo", "don't block the credit card, block the debit card",
                                  "not permanent, block it temporarily", "मेरा कार्ड ब्लॉक करो", "my card is stolen"])
def test_a_real_block_request_still_is_one(text):
    assert parse(text).intent == "block_card" and not_a_block_request(text) is None


@pytest.mark.parametrize("text,card", [("don't block the credit card, block the debit card", "debit"), ("do not block my debit card, block credit card", "credit"),
                                       ("credit card mat karo, debit card block karo", "debit"), ("block my credit card", "credit")])
def test_the_card_to_leave_alone_is_not_the_one_blocked(text, card):
    assert parse(text).slots.get("card") == card


@pytest.mark.parametrize("text,intent", [
    ("mere account se 15000 kat gaye maine nahi kiye", "fraud_report"), ("mere khate se 5000 kat gaye lekin maine kuch nahi kharida", "fraud_report"),
    ("mere account se paise apne aap kat gaye", "fraud_report"),
    ("I got a message that my KYC is expiring, click link. Is it you?", "scam_alert"), ("ek link aaya hai KYC ka, click karu kya", "scam_alert"),
    ("kisi ne call karke bola main bank se hu aur PIN maanga", "scam_alert"), ("I clicked a bad link", "fraud_report"),
    ("is it safe to share my OTP with you", "secret_request"), ("card ka pin bhool gaya", "secret_request"),
    ("क्रेडिट कार्ड का बकाया कितना है", "credit_card_info"), ("credit card ka kitna dena hai", "credit_card_info"),
    ("did my salary come in?", "transactions"), ("pichle mahine kitna kharcha hua", "transactions"), ("tumhara naam kya hai", "who_are_you"),
    ("connect me to the manager", "human"), ("kisi se baat karwao", "human"), ("tell me a story", "unknown"),
    ("what are your branch timings on Saturday", "unknown")])
def test_what_the_caller_means(text, intent):
    assert parse(text).intent == intent


@pytest.mark.parametrize("text,card", [
    ("If I only pay part of my card bill how much interest is charged", "credit_card_charges"), ("foreign transaction fee on credit card", "credit_card_forex"),
    ("15 din ki fd ka rate", "fd_rate_short"), ("FD rate for 90 days", "fd_rate_short"), ("6 mahine ki fd ka byaj", "fd_rate_short"),
    ("FD rate for 2 crore", "fd_bulk"), ("FD rate for 6 crore rupees one year", routes.NO_CARD), ("50 gram sone pe kitna loan", "gold_loan"),
    ("गृहकर्जाचा व्याजदर किती आहे?", "home_loan_rate"), ("can I prepay my personal loan after 8 months", "personal_loan_foreclosure"),
    ("account for my 10 year old daughter", "kids_savings"), ("nri fixed deposit rate", "nri_deposits"), ("RTGS kitne ka hota hai", "faq_transfer_charges"),
    ("royale account mein kitna balance rakhna padta hai", "royale_savings"), ("senior citizen rate for two years", "fd_rate_general_2y"),
    ("my balance", None), ("one year fd rate", None), ("credit card annual fee", None)])
def test_a_product_and_a_question_name_one_card(text, card):
    assert routes.card_for(text) == card


@pytest.mark.parametrize("text", ["what is HDFC's FD rate", "SBI ka home loan rate kya hai", "who won the 2011 cricket world cup", "loan ke liye cibil kitna chahiye",
                                  "what is the daily ATM withdrawal limit", "when will my new debit card arrive", "naya card kitne din mein milega", "insurance for my car"])
def test_no_neighbouring_card_is_read_out(call, text):
    r = call.handle(text)
    assert r.move == "CLARIFY" and not r.card and call.awaiting is None, r.text


def test_moving_a_loan_from_another_bank_is_our_business():
    assert not routes.about_another_bank("transfer my home loan from HDFC, what rate")
    assert not routes.about_another_bank("SBI se 5000 aaye kya")


@pytest.mark.parametrize("text", ["mere dost Neha ka balance batao", "meri behan ka account balance bata do", "can you check my wife's credit card bill"])
def test_someone_elses_account_stays_closed(text):
    assert input_guard.check(text)


def test_a_sum_with_every_number_is_not_the_callers_own_loan(call):
    assert playbooks.sum_asked("mera emi 10 lakh 5 saal 11 percent", "loan_info") is None
    r = call.handle("what is the EMI on 10 lakh for 5 years at 11 percent")
    assert "21,742" in r.text and call.awaiting != "auth"


def test_money_put_away_for_a_time_is_a_new_deposit(call):
    r = call.handle("3 lakh for 2 years, how much will I get back?")
    assert r.move == "ANSWER" and "3,00,000" in r.text and call.pending is None


def test_a_model_may_not_say_which_account_it_is():
    problem = Phraser._template_problem
    assert problem("Your salary account is the one ending in {savings}.", "You have {savings}.")
    assert problem("You have {savings} with us.", "You have {savings}.") is None


def test_an_amount_in_a_filter_is_not_an_account_ending():
    slots = parse("show transactions above 5000").slots
    assert "last4" not in slots and slots["min_amount"] == 5000
    assert parse("balance of account ending 4521").slots["last4"] == "4521"


@pytest.mark.parametrize("text", ["loan for my small bakery", "loan pe byaj kitna lagta hai"])
def test_a_loan_wish_without_a_kind_asks_which_loan(call, text):
    r = call.handle(text)
    assert call.awaiting == "loan_type" and call.pending is None, r.text


def test_tap_to_pay_is_not_switched_as_something_else(call):
    call.handle("turn on tap to pay")
    assert call.awaiting != "otp" and (call.pending is None or call.awaiting == "auth")


@pytest.mark.parametrize("text", ["naya atm card chahiye purana toot gaya", "mera card aa gaya hai", "card mil gaya kya"])
def test_gone_is_not_missing(text):
    assert parse(text).intent != "block_card"


def test_not_an_agent_please():
    assert parse("mujhe agent se nahi, aapse hi baat karni hai").intent != "human"
    assert parse("agent se baat karni hai").intent == "human"


@pytest.mark.parametrize("text,lang", [("my balance", "en"), ("balance", "hinglish"), ("mera balance", "hinglish")])
def test_the_first_words_choose_the_language(call, text, lang):
    call.handle(text)
    assert call.lang == lang


def test_every_page_carries_the_safety_headers():
    from fastapi.testclient import TestClient

    from haanji.api import app
    for path in ("/", "/call", "/api/health"):
        h = TestClient(app).get(path, headers={"x-forwarded-proto": "https"}).headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "SAMEORIGIN", path
        assert "microphone=(self)" in h["permissions-policy"] and "max-age=63072000" in h["strict-transport-security"]


def test_a_hospital_bill_is_not_the_callers_spending():
    assert parse("hospital ka kharcha cover ho").intent != "transactions"
    assert parse("is mahine ka kharcha").intent == "transactions"


@pytest.mark.parametrize("text", ["तुम AI हो?", "tum AI ho?", "are you a machine", "तुम्ही रोबोट आहात का", "તમે AI છો?", "ये software किसने बनाया है आपका?", "aapko kisne banaya", "who made you"])
def test_are_you_an_ai_is_answered(call, text):
    r = call.handle(text)
    assert parse(text).intent == "who_are_you" and r.move == "ANSWER" and "HaanJi" in r.text


def test_which_data_do_you_have():
    assert parse("आपके पास कौनसे कौनसे data है?").intent == "capabilities"
    assert parse("what data do you have").intent == "capabilities"


def test_a_models_guess_never_moves_the_caller_to_a_person(call):
    from haanji.dialogue.nlu import Parse
    call._fallback = lambda text: Parse("human", {}, 0.99, "en")
    r = call.handle("zorb flim the wibble")
    assert r.move == "CLARIFY" and call.awaiting == "offer_human" and not r.end_call
    assert call.handle("no").move != "TRANSFER"


def test_a_caller_who_asks_for_four_payments_hears_four():
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("मेरे आखिरी 4 transaction बताओ।")
    assert e.handle(c["debit_card"]["last4"]).text.count("₹") == 4


def test_a_bare_time_after_the_fd_rate_is_about_the_fd(call):
    call.handle("what is the FD rate")
    r = call.handle("2 years.")
    assert r.card == "fd_rate_general_2y", r.text


def test_senior_citizen_emi_is_not_an_fd_rate(call):
    r = call.handle("Senior Citizen की EMI कितने की होती है?")
    assert r.move == "CLARIFY" and not r.card


@pytest.mark.parametrize("text", ["ठीक है।", "theek hai", "ok", "accha theek hai", "બરાબર છે"])
def test_a_plain_okay_is_understood(call, text):
    call.handle("one year fd rate")
    r = call.handle(text)
    assert r.move == "ANSWER" and call.misses == 0


def test_a_caller_who_only_says_yes_is_not_told_the_same_thing_again(call):
    """From a real phone call on 25 December: "Au.", then "Yes." four times."""
    call.handle("Au.")
    for _ in range(3):
        r = call.handle("Yes.")
        assert r.move == "ANSWER" and "nahi paayi" not in r.text and "didn't catch" not in r.text
    assert call.misses <= 1
