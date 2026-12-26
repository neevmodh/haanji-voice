"""A fake KYC link, "which account?" and short follow-ups: found by asking the live site on 26 December 2026."""
import pytest

from haanji.dialogue.nlu import parse
from haanji.runtime import Runtime


@pytest.fixture
def rt():
    return Runtime.create(":memory:")


@pytest.fixture
def e(rt):
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    return e


@pytest.fixture
def two(rt):
    """A verified caller with two savings accounts, asked "which one?" after a balance question."""
    cif = next(c for c in rt.bank._customers if len(rt.bank.accounts(c)) == 2)
    ends = [a["account_number"][-4:] for a in rt.bank.accounts(cif)]
    e = rt.new_call(rt.bank._customers[cif]["mobile"])
    e.greet()
    e.handle("mera balance batao")
    e.handle(rt.bank.debit_card(cif)["last4"])
    assert e.awaiting == "clarify"
    return e, ends


@pytest.mark.parametrize("said", [
    "Mujhe KYC update ka link aaya hai, click karoon?", "SMS aaya hai KYC update karo link pe", "I got a link to update my KYC, should I click?",
    "WhatsApp par bank ka link aaya hai, sahi hai kya?", "Ek message aaya hai ki 5 lakh loan approved hai, link kholo",
    "मुझे केवाईसी अपडेट का लिंक आया है, क्लिक करूं?", "केवायसी अपडेट करण्यासाठी लिंक आली आहे, क्लिक करू का?", "મને KYC અપડેટની લિંક આવી છે, ક્લિક કરું?"])
def test_a_link_gets_do_not_click_and_no_transfer(e, said):
    r = e.handle(said)
    assert e._last_keys == ["scam_link"] and e.s.hold and e.awaiting is None and not r.end_call


@pytest.mark.parametrize("said,key", [("haan", "scam_pause"), ("maine PIN daal diya", None), ("haan bhar diya hai", "scam_pause"), ("nahi", "anything_else")])
def test_after_the_link_advice(e, said, key):
    e.handle("Mujhe KYC update ka link aaya hai, click karoon?")
    r = e.handle(said)
    assert (key in e._last_keys if key else e.awaiting == "offer_block") and not r.end_call


@pytest.mark.parametrize("said", [
    "Unhone bola refund ke liye UPI PIN daalo", "electricity bill ka message aaya hai aaj light kat jayegi number pe call karo",
    "koi mujhe paise double karne ko bol raha hai", "part time job ke liye 2000 deposit maang rahe hain",
    "kisi ne call kiya bete ke naam se paise maange", "customer care number google se mila, woh OTP maang raha hai", "SIM band ho jayegi bol rahe hain, 1 dabao"])
def test_common_scams_pause_every_change(e, said):
    e.handle(said)
    assert e._last_keys == ["scam_pause"] and e.s.hold and e.awaiting == "offer_block"


@pytest.mark.parametrize("said", [
    "mujhe KYC update karna hai", "KYC ka link bhej do", "KYC kaise update karun", "FD mein paisa kitne saal mein double hoga", "mera debit card light nahi dikha raha",
    "mere bete ke liye account kholna hai", "loan ke liye kitni processing fee hai", "naukri karta hoon, home loan milega", "OTP nahi aaya", "app ka link do",
    "sabse zyada kharcha kahan hua", "beti ki shaadi ke liye paise chahiye", "UPI limit kitni hai", "aap OTP kyun maangte ho"])
def test_ordinary_sentences_are_no_scam(said):
    assert parse(said).intent != "scam_alert"


def test_asking_for_a_kyc_link_goes_to_the_team(e):
    e.handle("KYC ka link bhej do")
    assert "account_service" in e._last_keys


@pytest.mark.parametrize("said,n", [("pehla wala", 0), ("pela vala", 0), ("pahle wale ka", 0), ("koi bhi", 0), ("doosra wala", 1)])
def test_which_account_by_place(two, said, n):
    e, ends = two
    r = e.handle(said)
    assert ends[n] in r.text and r.move == "ANSWER"


@pytest.mark.parametrize("said", ["dono ka batao", "both", "jisme zyada paise hai"])
def test_which_account_both(two, said):
    e, ends = two
    r = e.handle(said)
    assert all(x in r.text for x in ends) and e.awaiting is None
    assert "anything_else" not in [x.key for x in r.parts[:-1]]


@pytest.mark.parametrize("said", ["17 wala", "satrah wala", "seventeen"])
def test_which_account_by_its_last_two_digits(e, said):
    e._said = said
    assert e._ending_said([{"last4": "0017"}, {"last4": "0018"}]) == "0017"
    assert e._ending_said([{"last4": "0017"}, {"last4": "1117"}]) is None


def test_a_misheard_choice_is_asked_again_in_short_never_guessed(two):
    e, ends = two
    r = e.handle("Kya bana?")                       # "pehla wala", as the phone line heard it
    assert e._last_keys == ["which_account_again"] and e.awaiting == "clarify" and "₹" not in r.text and all(x in r.text for x in ends)
    assert ends[1] in e.handle(ends[1]).text


@pytest.mark.parametrize("said", ["माझ्या खात्यातून ₹5000 गेले", "मेरे खाते से ₹5000 कट गए"])
def test_a_sum_that_left_the_account_is_a_report(said):
    assert parse(said).intent == "fraud_report"


def test_a_gold_loan_amount_is_understood(e):
    e.handle("gold loan chahiye")
    e.handle("2 lakh")
    assert e._last_keys == ["gold_amount"]
    e.handle("FD ka rate kya hai")
    e.handle("2 lakh")
    assert "gold_amount" not in e._last_keys


@pytest.mark.parametrize("said", ["hello sunai de raha hai?", "can you hear me", "namaste", "aapko meri aawaz aa rahi hai?"])
def test_a_caller_checking_the_line_is_answered(e, said):
    r = e.handle(said)
    assert e._last_keys == ["listening"] and r.move == "ANSWER"


def test_checking_the_line_keeps_the_open_question(e):
    e.handle("mera balance batao")
    e.handle("hello sunai de raha hai?")
    assert "hear_you" in e._last_keys and e.awaiting == "auth"


@pytest.mark.parametrize("said", ["mera ATM se paisa nahi nikla par kat gaya", "UPI fail ho gaya paisa kat gaya kab wapas aayega", "payment failed but money was deducted"])
def test_a_failed_payment_looks_at_the_debits_not_at_a_card_block(e, said):
    r = e.handle(said)
    assert e._last_keys[0] == "payment_failed" and e.pending["intent"] == "transactions" and e.awaiting == "auth" and not r.end_call


@pytest.mark.parametrize("said", ["mere khaate se paise kat gaye maine nahi kiye", "ATM se kisi ne paise nikal liye", "UPI se 5000 kat gaye, maine payment nahi kiya"])
def test_money_the_caller_did_not_send_is_still_fraud(e, said):
    e.handle(said)
    assert "payment_failed" not in e._last_keys and parse(said).intent == "fraud_report"


@pytest.mark.parametrize("said", ["mera registered mobile number change karna hai", "nominee add karna hai", "change my address"])
def test_changes_that_need_papers_go_to_the_team(e, said):
    e.handle(said)
    assert e._last_keys == ["account_service"]


@pytest.mark.parametrize("said", ["RBI ka repo rate kya hai", "interest certificate chahiye"])
def test_no_neighbouring_answer(e, said):
    r = e.handle(said)
    assert not r.citations and r.move == "CLARIFY"


def test_a_model_is_not_asked_about_a_gold_loan_amount(e):
    class Wrong:                                    # the live AWS model took "2 lakh" for a question it could not place
        model = "test"
        asked = []

        def understand(self, text, ctx=None):
            self.asked.append(text)
            return None

    e._fallback = Wrong()
    e.handle("gold loan chahiye")
    e.handle("2 lakh")
    assert e._last_keys == ["gold_amount"] and "2 lakh" not in Wrong.asked
