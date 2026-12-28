"""28 Dec 2026, live models: "Is my debit card active for online use?" was sometimes taken as "switch it on" and a code was sent."""
import pytest

from haanji.dialogue.nlu import Parse
from haanji.runtime import Runtime

ASKS = ["Is my debit card active for online use?", "Is online shopping on for my card?", "kya mera card online chalu hai?", "mera debit card online ke liye active hai kya",
        "Are ATM withdrawals enabled on my card?", "क्या मेरा डेबिट कार्ड ऑनलाइन चालू है?", "माझे डेबिट कार्ड ऑनलाइन सुरू आहे का?", "મારું ડેબિટ કાર્ડ ઓનલાઇન ચાલુ છે?",
        "कुछ बंद करने से पहले बताइए कि अभी card पर कौन-कौन से transactions enabled हैं", "which transactions are enabled on my card", "can you check if online use is on for my card"]
CHANGES = ["Activate my debit card for online use", "card online chalu karo", "turn on online payments", "can you turn on online for my card?", "kya aap mera card online chalu kar sakte ho?",
           "online band kar do", "is it possible to enable online use on my card", "ऑनलाइन चालू कर दो", "ઓનલાઇન ચાલુ કરો", "ऑनलाइन सुरू करा", "online band hai, chalu kar do", "ऑनलाइन बंद है, चालू कर दीजिए"]


def ready(monkeypatch):
    monkeypatch.setenv("HAANJI_NLU", "ai")
    rt = Runtime.create()
    c = next(c for c in rt.bank._customers.values() if len(c["savings_accounts"]) == 1 and c["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet("en")
    e.handle("what is my balance")
    e.handle(c["debit_card"]["last4"])
    e._fallback = lambda text: Parse("card_channel", {"channel": "ecom", "enabled": True}, 0.99, "en")      # a model that always hears "switch it on"
    return e


@pytest.mark.parametrize("text", ASKS)
def test_a_question_about_the_switches_is_answered_without_a_code(monkeypatch, text):
    e = ready(monkeypatch)
    r = e.handle(text)
    assert e.turn_intent == "debit_card_status" and e.awaiting != "otp" and "otp_sent" not in [p.key for p in r.parts]


@pytest.mark.parametrize("text", CHANGES)
def test_a_wish_to_change_a_switch_still_needs_the_code(monkeypatch, text):
    e = ready(monkeypatch)
    e.handle(text)
    assert e.turn_intent == "card_channel" and e.awaiting in ("otp", "clarify")
