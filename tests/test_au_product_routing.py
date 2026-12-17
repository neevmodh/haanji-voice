"""Questions about AU products that were misread: "machinery" heard as "are you a machine?", and a loan against
the caller's own vehicle heard as a question about the caller's existing loan."""
import os
from pathlib import Path

import pytest

from haanji.dialogue.nlu import parse


@pytest.mark.parametrize("q", ["Do you give term loans for machinery?", "machinery loan ke baare mein batao",
                               "loan for buying machines"])
def test_machinery_is_not_a_question_about_the_agent(q):
    assert parse(q).intent != "who_are_you"


def test_are_you_a_machine_is_still_who_are_you():
    assert parse("are you a machine?").intent == "who_are_you"
    assert parse("kya aap robot ho").intent == "who_are_you"


@pytest.mark.parametrize("q", ["meri gaadi par loan mil sakta hai kya", "Can I get a loan against my car?",
                               "apne tractor par loan milega kya", "loan against my truck"])
def test_a_loan_against_a_vehicle_is_a_product_question(q):
    assert parse(q).intent == "kb_question"


def test_the_callers_own_loan_is_still_personal():
    assert parse("mera loan kitna baaki hai").intent == "loan_info"
    assert parse("meri EMI kab hai").intent == "loan_info"


AU_KB = Path("data/private/au_fact_cards.yaml")


@pytest.mark.skipif(not AU_KB.exists(), reason="AU's private knowledge cards are not in this checkout")
@pytest.mark.parametrize("section,q", [
    ("AU Loan Against Vehicle", "meri gaadi par loan mil sakta hai kya"),
    ("AU Loan Against Vehicle", "Can I get a loan against my car?"),
    ("AU Business Vehicle Loan", "I want a tractor loan"),
    ("AU Business Vehicle Loan", "ट्रैक्टर लोन के बारे में बताइए"),
    ("AU Term Loan", "Do you give term loans for machinery?"),
    ("AU Term Loan", "lease rental discounting kya hai"),
    ("AU Platinum World Program", "Tell me about Platinum World for NRIs"),
    ("Company Secretaries", "Is there an account for company secretaries?"),
])
def test_every_au_product_section_has_an_answer(monkeypatch, section, q):
    monkeypatch.setenv("HAANJI_KB", str(AU_KB))
    from haanji.runtime import Runtime
    r = Runtime.create().new_call(None).handle(q)
    assert r.move == "ANSWER" and any(section in c for c in r.citations), (r.move, r.citations, r.text[:80])
