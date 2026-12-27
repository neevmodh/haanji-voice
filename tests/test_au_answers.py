"""AU's own test questions, checked for what is said and not only for where the turn went."""
import pytest

from haanji.kb.short import own_fact
from haanji.runtime import Runtime


def start(accounts=None, **has):
    """A verified call for the first customer that fits."""
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values()
             if (accounts is None or len(c["savings_accounts"]) == accounts) and all(bool(c[k]) == v for k, v in has.items()))
    e = rt.new_call(c["mobile"])
    e.greet("en")
    return e, c


def verified(e, c, text):
    r = e.handle(text)
    if e.awaiting == "auth":
        r = e.handle(c["savings_accounts"][0]["account_number"][-4:])
    return r


@pytest.mark.parametrize("ask", ["I have two accounts with your bank. Please tell me the balance in both accounts separately.",
                                 "मेरे bank में दो accounts हैं। दोनों का balance अलग-अलग बता दीजिए।"])
def test_both_balances_are_given_when_both_are_asked_for(ask):
    e, c = start(accounts=2)
    r = verified(e, c, ask)
    assert [p.key for p in r.parts].count("balance") == 2, r.text
    assert all(a["account_number"][-4:] in r.text for a in c["savings_accounts"])


def test_one_balance_still_asks_which():
    e, c = start(accounts=2)
    assert "balance" in [p.key for p in verified(e, c, "What is my balance?").parts]
    e._account = None
    assert e.handle("What is my balance?").parts[0].key == "which_account"


@pytest.mark.parametrize("ask", ["Is this interest rate fixed for everyone, or will my actual rate depend on my profile?",
                                 "क्या यह interest rate सभी के लिए fixed है, या मेरा actual rate मेरी profile पर depend करेगा?",
                                 "हा व्याजदर सगळ्यांसाठी सारखा असतो का?", "શું આ વ્યાજદર બધા માટે સરખો છે?",
                                 "kya yeh interest rate sabke liye same hai?"])
def test_a_rate_is_not_the_same_for_everyone(ask):
    e, _ = start()
    r = e.handle(ask)
    assert r.parts[0].key == "rate_by_profile" and r.citations, r.text


@pytest.mark.parametrize("ask, key", [("How many EMIs have I paid, and how many are still left?", "loan_paid_left"),
                                      ("मेरी कितनी EMIs भर चुकी हैं और कितनी बाकी हैं?", "loan_paid_left"),
                                      ("How many EMIs are left?", "loan_left")])
def test_paid_and_left(ask, key):
    assert own_fact("loan_info", ask) == key


@pytest.mark.parametrize("ask", ["I want to repay my loan early. What is the current foreclosure amount?",
                                 "मैं loan जल्दी बंद करना चाहता हूँ। अभी foreclosure amount कितना है?"])
def test_foreclosure_is_one_question_about_the_loan(ask):
    e, c = start(loan=True)
    keys = [p.key for p in verified(e, c, ask).parts]
    assert "loan_detail_unknown" in keys and not {"balance", "which_account"} & set(keys)


def test_which_card_do_you_mean_names_the_cards_and_changes_nothing():
    e, c = start(debit_card=True, credit_card=True)
    verified(e, c, "What is my balance?")
    e.awaiting = e.clarify = None
    r = e.handle("Wait, don't block it yet. First tell me which card you are referring to.")
    assert "cards_held" in [p.key for p in r.parts], r.text
    assert c["debit_card"]["last4"] in r.text and c["credit_card"]["last4"] in r.text
    assert c["debit_card"]["status"] == "ACTIVE" and r.move != "ACT"


def test_which_card_says_nothing_about_the_cards_before_the_check():
    e, c = start(debit_card=True)
    r = e.handle("Wait, don't block it yet. First tell me which card you are referring to.")
    assert c["debit_card"]["last4"] not in r.text


def test_the_only_account_is_offered_and_yes_takes_it():
    e, c = start(accounts=1)
    last4 = c["savings_accounts"][0]["account_number"][-4:]
    asked = "4512" if last4 != "4512" else "4513"
    r = verified(e, c, f"Tell me the balance in the account ending in {asked}.")
    if r.parts[-1].key != "only_account":
        r = e.handle(f"balance in the account ending {asked}")
    assert [p.key for p in r.parts][-2:] == ["no_such_account", "only_account"], r.text
    assert "balance" in [p.key for p in e.handle("yes").parts]
