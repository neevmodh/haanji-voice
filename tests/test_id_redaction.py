"""#69: Indian identifiers are masked with typed placeholders before they reach any sink."""
import json
import random

import httpx
import pytest

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.engine import CallEngine
from haanji.dialogue.llm_nlu import LlmUnderstanding
from haanji.dialogue.templates import say
from haanji.gate import PolicyGate
from haanji.gate.masking import id_kinds, redact, verhoeff_check_digit, verhoeff_valid
from haanji.kb import KnowledgeBase
from haanji.ledger.store import CallLedger


def aadhaar(prefix11: str = "23456789012") -> str:
    return prefix11 + verhoeff_check_digit(prefix11)


GOOD = aadhaar()                       # 12 digits, passes Verhoeff
BAD = GOOD[:-1] + str((int(GOOD[-1]) + 1) % 10)   # same number, wrong check digit
SP = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
      "8": "eight", "9": "nine"}
HI = {"0": "शून्य", "1": "एक", "2": "दो", "3": "तीन", "4": "चार", "5": "पांच", "6": "छह", "7": "सात", "8": "आठ", "9": "नौ"}


def spoken(digits, table):
    return " ".join(table[d] for d in digits)


# ------------------------------------------------------------------ Verhoeff
def test_verhoeff_known_vector_and_roundtrip():
    assert verhoeff_check_digit("236") == "3"          # the textbook example: 2363 is valid
    assert verhoeff_valid("2363") and not verhoeff_valid("2364")


def test_verhoeff_catches_every_single_digit_error_and_adjacent_swap():
    rng = random.Random(7)
    for _ in range(200):
        body = "".join(rng.choice("0123456789") for _ in range(11))
        num = body + verhoeff_check_digit(body)
        assert verhoeff_valid(num)
        i = rng.randrange(12)
        wrong = num[:i] + str((int(num[i]) + rng.randrange(1, 10)) % 10) + num[i + 1:]
        assert not verhoeff_valid(wrong)
        j = rng.randrange(11)
        if num[j] != num[j + 1]:
            assert not verhoeff_valid(num[:j] + num[j + 1] + num[j] + num[j + 2:])


# ------------------------------------------------------------------ positives, all six types
POSITIVES = [
    # PAN
    ("my pan is ABCDE1234F", "[PAN]", "ABCDE1234F"),
    ("mera PAN number ABCPE1234F hai", "[PAN]", "ABCPE1234F"),
    ("pan abcpe1234f please", "[PAN]", "abcpe1234f"),
    ("मेरा पैन ABCPE1234F है", "[PAN]", "ABCPE1234F"),
    ("it is A B C D E one two three four F", "[PAN]", "1234"),
    ("it is A B C P E 1 2 3 4 F", "[PAN]", "1234"),
    ("मेरा पैन ए बी सी पी ई एक दो तीन चार एफ है", "[PAN]", "एफ"),
    ("pan is ABCDE-1234-F", "[PAN]", "1234"),
    # Aadhaar
    (f"aadhaar {GOOD}", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD),
    (f"my aadhaar number is {GOOD[:4]} {GOOD[4:8]} {GOOD[8:]}", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD[4:8]),
    (f"aadhaar {GOOD[:4]}-{GOOD[4:8]}-{GOOD[8:]}", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD[4:8]),
    (f"mera aadhaar {spoken(GOOD, SP)} hai", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD[:6]),
    (f"मेरा आधार {spoken(GOOD, HI)} है", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD[:6]),
    (f"आधार {''.join(chr(0x966 + int(c)) for c in GOOD)}", f"[AADHAAR-xx{GOOD[-2:]}]", GOOD[:6]),
    # voter ID (EPIC)
    ("my voter id is ABC1234567", "[VOTER-ID]", "1234567"),
    ("voter card xyz7654321", "[VOTER-ID]", "7654321"),
    ("voter id A B C one two three four five six seven", "[VOTER-ID]", "1234567"),
    ("मेरा वोटर आईडी ABC1234567 है", "[VOTER-ID]", "1234567"),
    # passport: only with its context word
    ("my passport number is K1234567", "[PASSPORT]", "1234567"),
    ("passport K 1 2 3 4 5 6 7", "[PASSPORT]", "1234567"),
    ("K1234567 mera passport hai", "[PASSPORT]", "1234567"),
    ("मेरा पासपोर्ट K1234567 है", "[PASSPORT]", "1234567"),
    # UPI id
    ("my upi id is ramesh.k@okaxis", "[UPI]", "ramesh"),
    ("upi 9876543210@ybl", "[UPI]", "9876543210"),
    ("ramesh dot k at okaxis", "[UPI]", "ramesh"),
    ("ramesh dot k at the rate okaxis", "[UPI]", "ramesh"),
    # email
    ("email me at name@example.com", "[EMAIL]", "name@"),
    ("my mail is first.last+bank@mail.co.in", "[EMAIL]", "first.last"),
    ("name at the rate example dot com", "[EMAIL]", "example"),
]


@pytest.mark.parametrize("text,placeholder,leak", POSITIVES)
def test_identifier_is_masked_with_its_typed_placeholder(text, placeholder, leak):
    out = redact(text)
    assert placeholder in out, (text, out)
    assert leak not in out, (text, out)
    assert redact(out) == out, "redaction must be idempotent: the ledger redacts a second time"


def test_aadhaar_keeps_two_digits_never_four():
    out = redact(f"aadhaar {GOOD}")
    assert out.count(GOOD[-2:]) == 1 and GOOD[-4:] not in out


def test_a_12_digit_number_that_fails_the_checksum_is_masked_as_a_number_not_aadhaar():
    for text in (f"number {BAD}", f"number {BAD[:4]} {BAD[4:8]} {BAD[8:]}"):
        out = redact(text)
        assert "AADHAAR" not in out and BAD not in out.replace(" ", "")
        assert f"[NUMBER-{BAD[-4:]}]" in out


def test_a_16_digit_card_number_is_never_taken_for_an_aadhaar():
    # the first 12 digits of a 4-4-4-4 card could pass the checksum: they must not be cut off from the last 4
    cards = []
    rng = random.Random(3)
    while len(cards) < 12:
        head = str(rng.randrange(2, 10)) + "".join(rng.choice("0123456789") for _ in range(10))
        cards.append(head + verhoeff_check_digit(head) + "4521")   # first 12 pass Verhoeff on purpose
    for c in cards:
        out = redact(f"card {c[:4]} {c[4:8]} {c[8:12]} {c[12:]}")
        assert "AADHAAR" not in out and "[NUMBER-4521]" in out, out
        assert redact(f"card {c}") == "card [NUMBER-4521]"


def test_kinds_reported_for_the_data_minimisation_reply():
    assert id_kinds(f"aadhaar {GOOD}") == {"aadhaar"}
    assert id_kinds("pan ABCDE1234F and email a@b.com") == {"pan", "email"}
    assert id_kinds("what is the fd rate") == set()
    assert id_kinds(f"number {BAD}") == set()     # not an Aadhaar, so not labelled as one


# ------------------------------------------------------------------ negatives
NEGATIVES = [
    "what is the interest rate on a one year fixed deposit",
    "the rate is 7.25 percent for 400 days",
    "my account ending 4521 and card ending 8890",
    "block reference BLK-88214 and UBL-88215",
    "the payment of ₹21,819 is due on 12 January 2027",
    "my emi is 12,500 rupees on the 5th",
    "I want the Royale Platinum card",
    "what is the daily NEFT, IMPS and UPI limit",
    "mujhe PAN card ke liye apply karna hai",
    "mera aadhaar card kho gaya",
    "my passport is expired, can I use something else",
    "call me back on 9876543210",
    "the IFSC is AUBL0002345",
    "customer CIF100023 asked",
    "option a or b or c, I will take a",
    "ek do teen",
    "मेरा बैलेंस बताओ",
    "बेटे का नाम A B C है",
    "A B C D E and then 2027 F",
    "write to us at our branch on MG Road at 5 pm",
    "come at the rate card page",
    "fd 2 lakh at 7 percent",
    "I paid 1 2 3 rupees",
]


@pytest.mark.parametrize("text", NEGATIVES)
def test_ordinary_text_is_not_masked_as_an_identifier(text):
    out = redact(text)
    assert not any(tag in out for tag in ("[PAN]", "[AADHAAR", "[VOTER", "[PASSPORT]", "[UPI]", "[EMAIL]")), (text, out)
    assert id_kinds(text) == set()


def test_everything_in_the_benchmark_sets_survives_unchanged_as_far_as_identifiers_go():
    from pathlib import Path

    import yaml
    bench = Path(__file__).resolve().parents[1] / "bench"
    texts = []
    for f in ("nlu_cases.yaml", "heldout_cases.yaml", "heldout_b_cases.yaml", "heldout_d.yaml"):
        texts += [c["text"] for c in yaml.safe_load((bench / f).read_text()) if "text" in c and c.get("kind") != "pii"]
    for f in ("journeys.yaml", "journeys_c.yaml"):
        for case in yaml.safe_load((bench / f).read_text()):
            texts += [s["say"] for s in case["steps"] if "say" in s]
    assert len(texts) > 250
    hit = [t for t in texts if id_kinds(t)]
    assert not hit, hit


# ------------------------------------------------------------------ inside a call
def engine(llm=None, ledger=None):
    events = []

    def audit(e, p):
        events.append((e, p))
        if ledger is not None:
            ledger.append(e, p)
    bank = SimulatedCoreBanking(generate())
    return CallEngine(PolicyGate(bank, None), KnowledgeBase(), "9000000000", audit=audit, fallback=llm), events


SAID = [f"my aadhaar is {GOOD}", "mera PAN ABCDE1234F hai", "voter id ABC1234567"]
RAW = [GOOD, "ABCDE1234F", "ABC1234567"]


def test_id_not_needed_exists_in_every_language_and_never_asks_for_one():
    from haanji.gate.masking import contains_secret_request
    for lang in ("en", "hinglish", "hi", "mr", "gu"):
        s = say("id_not_needed", lang)
        assert s and not contains_secret_request(s), lang


@pytest.mark.parametrize("said", SAID)
def test_a_caller_who_reads_out_an_id_is_told_it_is_not_needed(said):
    e, events = engine()
    e.greet()
    r = e.handle(said)
    assert say("id_not_needed", e.lang) in r.text
    assert int(e.s.tier) == 0
    assert any(k == "security_event" and p.get("type") == "id_shared" for k, p in events)


def test_the_id_is_never_taken_for_a_card_ending_while_the_caller_is_being_verified():
    from haanji.runtime import Runtime
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if not c["credit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("mera balance batao")
    assert e.awaiting == "auth"
    r = e.handle(f"aadhaar {GOOD}")
    assert e.awaiting == "auth" and int(e.s.tier) == 0
    assert say("id_not_needed", e.lang) in r.text and say("ask_verify", e.lang) in r.text
    # and the caller can still verify afterwards
    assert e.handle(c["debit_card"]["last4"]).move != "VERIFY" or int(e.s.tier) >= 1


def test_ledger_handoff_and_model_input_hold_only_placeholders():
    ledger = CallLedger(":memory:")
    seen = []

    def handler(req):
        seen.append(req.content.decode())
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"intent": "unknown"}'}}]})
    import os
    os.environ.update(LLM_BASE_URL="https://llm.test/v1", LLM_API_KEY="k", LLM_MODEL="m")
    try:
        llm = LlmUnderstanding(client=httpx.Client(transport=httpx.MockTransport(handler)))
        llm_input = llm(f"my aadhaar {GOOD} and PAN ABCDE1234F and voter ABC1234567 and ramesh.k@okaxis")
    finally:
        for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            os.environ.pop(k, None)
    assert llm_input is None and seen
    for raw in RAW + ["ramesh.k"]:
        assert raw not in seen[0]
    assert "[PAN]" in seen[0] and "[VOTER-ID]" in seen[0] and "[UPI]" in seen[0]

    e, events = engine(ledger=ledger)
    e.greet()
    for said in SAID:
        e.handle(said)
    r = e.handle("i want to talk to a person")
    packet = r.handoff or next(p for k, p in reversed(events) if k == "handoff")
    blob_handoff = json.dumps(packet, ensure_ascii=False)
    blob_ledger = json.dumps(ledger.events(), ensure_ascii=False)
    blob_audit = json.dumps(events, ensure_ascii=False, default=str)
    for raw in RAW:
        assert raw not in blob_handoff and raw not in blob_ledger and raw not in blob_audit, raw
    assert "[PAN]" in blob_audit and "[VOTER-ID]" in blob_audit and "[AADHAAR-xx" in blob_audit


def test_the_analytics_panel_counts_ids_shared():
    from haanji.ledger.analytics import compute
    ledger = CallLedger(":memory:")
    e, _ = engine(ledger=ledger)
    e.greet()
    e.handle("mera PAN ABCDE1234F hai")
    a = compute(ledger.events())
    assert a["security"]["events"] >= 1
