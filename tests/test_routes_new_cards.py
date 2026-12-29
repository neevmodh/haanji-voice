"""Bank questions that were taken for the caller's own record, or got a neighbouring card (29 Dec 2026)."""
import pytest

from haanji.kb.routes import card_for, product_for
from haanji.lang.roman import spoken_language
from haanji.runtime import Runtime


@pytest.mark.parametrize("said,card", [
    ("How many free ATM transactions do I get?", "atm_free_withdrawals"), ("एटीएम से कितनी बार मुफ्त पैसे निकाल सकते हैं", "atm_free_withdrawals"),
    ("Kaun se account mein airport lounge milta hai?", "lounge_by_account"), ("Which account gives cashback?", "cashback_accounts"),
    ("Personal loan ke liye guarantor chahiye kya?", "personal_loan_security"), ("What happens if I do not maintain the minimum balance?", "balance_shortfall_charge"),
    ("How do I apply for a home loan?", "home_loan_apply")])
def test_a_question_about_the_bank_comes_before_the_account_check(said, card):
    assert product_for(said) == card


@pytest.mark.parametrize("said", ["ATM se mera paisa nahi nikla", "my home loan EMI", "mere account mein kitna balance hai", "block my ATM card"])
def test_the_callers_own_matter_is_left_alone(said):
    assert product_for(said) is None


def test_two_wheeler_and_gold_questions():
    assert card_for("bike loan milega kya").startswith("two_wheeler_loan") and card_for("Gold loan kaun le sakta hai?").startswith("gold_loan_eligibility")


def test_milta_hai_is_hinglish_not_marathi():
    assert spoken_language("Zenith Plus par lounge access milta hai?", "hinglish") == "hinglish"


def test_the_callers_name_is_not_read_out():
    rt = Runtime.create(":memory:")
    who = next(iter(rt.bank._customers.values()))
    e = rt.new_call(who["mobile"])
    e.greet()
    r = e.handle("Mera naam kya hai?")
    assert r.parts[0].key == "your_name" and who["name"].split()[0] not in r.text


def test_a_legal_line_is_never_reworded(monkeypatch):
    """ "IRDAI does not sell policies" came back from the model as "we do not sell IRDAI policies" (29 Dec 2026)."""
    from haanji.dialogue.writer import Writer
    monkeypatch.setenv("HAANJI_WRITER", "llm")
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    w = Writer()
    monkeypatch.setattr(w, "_ask", lambda *a: pytest.fail("the model was asked"))
    text = "We offer health plans. Insurance is the subject matter of solicitation."
    assert w.write(text, text, [], "health_insurance", "ANSWER", "en", [], lambda *a: None, "c") is None
