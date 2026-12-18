"""Every row of AU's rate sheet (Rates at a Glance, 23 April 2026) that a caller could ask about has an answer.

These cases read AU's private knowledge cards, so they skip in a checkout without them. The checks name only
the rate-sheet section a reply cites, never a figure, so no AU value is written into the public repo."""
from pathlib import Path

import pytest

AU_KB = Path("data/private/au_fact_cards.yaml")
pytestmark = pytest.mark.skipif(not AU_KB.exists(), reason="AU's private knowledge cards are not in this checkout")


@pytest.mark.parametrize("section,q", [
    ("Domestic retail term deposits", "What is the FD rate for 18 months?"),
    ("Domestic retail term deposits", "40 mahine ki fd par kitna byaj milega"),
    ("non-callable", "What rate do I get on an FD above 1 crore?"),
    ("Planet First", "Tell me about the green fixed deposit"),
    ("Non-resident savings and retail fixed deposits", "What is the NRE FD rate?"),
    ("FCNR", "Do you have FCNR deposits?"),
    ("FCNR", "dollar mein fd kar sakte hain kya"),
    ("Educational", "What is the education loan interest rate?"),
    ("Educational", "consumer durable loan ka rate kya hai"),
    ("foreign currency markup", "What is the forex markup on a credit card?"),
    ("cross currency markup", "debit card abroad charges kitne hain"),
    ("Credit cards: other charges", "What is the EMI conversion charge?"),
    ("Drafts", "demand draft cancel karne ka charge"),
])
def test_rate_sheet_row_has_an_answer(monkeypatch, section, q):
    monkeypatch.setenv("HAANJI_KB", str(AU_KB))
    monkeypatch.setenv("HAANJI_TRANSLATE", "0")
    from haanji.runtime import Runtime
    r = Runtime.create().new_call(None).handle(q)
    assert r.move == "ANSWER" and any(section in c for c in r.citations), (r.move, r.citations, r.text[:80])


def test_a_four_year_deposit_keeps_the_long_tenure_rate(monkeypatch):
    monkeypatch.setenv("HAANJI_KB", str(AU_KB))
    from haanji.kb.store import KnowledgeBase
    assert KnowledgeBase().search("what about a 4 year fd")[0].card["id"] == "fd_rate_long"
