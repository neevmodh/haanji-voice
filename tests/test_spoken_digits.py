import pytest

from haanji.dialogue.nlu import parse
from haanji.lang.digits import native_to_ascii, normalize_spoken_digits as n


@pytest.mark.parametrize("said,expect", [
    ("one three six two", "1362"),
    ("it ends in one three six two please", "1362"),
    ("ek teen chhe do", "1362"),
    ("double five six eight", "5568"),
    ("एक तीन छह दो", "1362"),
    ("१३६२", "1362"),
    ("૧૩૬૨", "1362"),
    ("એક ત્રણ છ બે", "1362"),
    ("एक तीन सहा दोन", "1362"),
    ("13 six 2", "1362"),
    ("one-three-six-two", "1362"),
])
def test_spoken_last4(said, expect):
    assert expect in n(said)
    assert parse(said).slots.get("last4") == expect


@pytest.mark.parametrize("text", ["haan kar do", "which one is it", "do it now", "mera card band kar do",
                                  "ek second", "one moment please"])
def test_ordinary_words_are_untouched(text):
    assert n(text) == text


def test_native_numerals():
    assert native_to_ascii("₹२,५०० ending ৪৫২১") == "₹2,500 ending 4521"


def test_spoken_otp_is_redacted():
    from haanji.gate.masking import redact
    out = redact("my otp is four four five five six six")
    assert "445566" not in out and "four four" not in out and "[REDACTED]" in out
    out = redact("account number ek do teen chaar paanch chhe saat aath nau shunya ek do")
    assert "123456789012" not in out and "[NUMBER-9012]" in out


def test_verify_by_spoken_digits_in_a_call():
    from haanji.bank_sim import SimulatedCoreBanking
    from haanji.bank_sim.synthetic import generate
    from haanji.dialogue.engine import CallEngine
    from haanji.gate import PolicyGate
    from haanji.kb import KnowledgeBase
    from haanji.lang.digits import _WORDS
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    words = {str(v): k for k, v in _WORDS.items() if k.isascii() and len(k) > 2 and k in
             {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}}
    spoken = " ".join(words[d] for d in c["debit_card"]["last4"])
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"])
    e.greet()
    assert e.handle("what is my balance").move == "VERIFY"
    r = e.handle(f"it ends with {spoken}")
    assert r.move in ("ANSWER", "CLARIFY"), r.text
