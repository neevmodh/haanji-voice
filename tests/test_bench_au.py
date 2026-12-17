"""The AU acceptance runner, on synthetic data and a made-up case file (AU's cases stay private)."""
import yaml

from haanji import bench_au
from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.kb import KnowledgeBase
from haanji.kb.store import SAMPLE_KB

CASES = {
    "single": [
        {"id": "1", "section": "Loan", "lang": "en", "text": "how much is left on my loan", "expect": ["tool:get_loan"],
         "needs": ["loan"]},
        {"id": "2", "section": "Product", "lang": "en", "text": "what is the home loan interest rate", "expect": ["kb"]},
        {"id": "3", "section": "Cards", "lang": "en", "text": "block my card ending 0000", "expect": ["tool:block_card"],
         "no_such": "0000"},
        {"id": "4", "section": "Product", "lang": "en", "text": "what is the home loan interest rate",
         "expect": ["tool:get_loan"]},   # deliberately wrong: must show up as a miss
    ],
    "multi": [
        {"id": "G", "lang": "en", "turns": ["please connect me to a person"], "expect": ["transfer"]},
        {"id": "A", "lang": "en", "needs": ["two_accounts"], "turns": ["how much money is in my account"],
         "expect": ["clarify"]},
    ],
}


def _run(tmp_path):
    p = tmp_path / "cases.yaml"
    p.write_text(yaml.safe_dump(CASES))
    return bench_au.run(p, SimulatedCoreBanking(generate()), KnowledgeBase(SAMPLE_KB),
                        report_path=tmp_path / "report.md")


def test_scores_routes_and_records_misses(tmp_path):
    r = _run(tmp_path)
    assert r["n"] == 6 and r["passed"] == 5 and r["invented"] == 0
    assert [m["id"] for m in r["misses"]] == ["4"]
    assert "5/6" in (tmp_path / "report.md").read_text()


def test_a_bank_answer_is_not_a_kb_answer(tmp_path):
    r = _run(tmp_path)
    assert r["by_section"]["Loan"] == [1, 1]   # cites the core system, routed as tool:get_loan


def test_acting_on_a_card_the_customer_lacks_counts_as_invented():
    class R:
        move, text, citations, gate = "ANSWER", "Your card ending 0000 is now blocked.", [], []
    assert bench_au._invented(R, "0000")
    R.text = "I don't see a card ending 0000."
    assert not bench_au._invented(R, "0000")


def test_private_review_counts_unplayed_turns_and_includes_successes(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(yaml.safe_dump({"single": CASES["single"][:1], "multi": [
        {"id": "X", "lang": "en", "turns": ["please block my debit card", "yes"],
         "expect": ["no_action", "no_action"]}]}))
    result = bench_au.run(path, SimulatedCoreBanking(generate()), KnowledgeBase(SAMPLE_KB),
                          write=False, review=True)
    assert result["cases"] == 2 and result["planned"] == 3
    assert result["unplayed"] == [("X", 1)]
    assert len(result["review"]) == result["n"] == 2
    assert "how much is left on my loan" in bench_au.render(result)
    assert not _run(tmp_path)["review"]


def test_unequal_turns_and_expectations_are_rejected(tmp_path):
    import pytest

    path = tmp_path / "cases.yaml"
    path.write_text(yaml.safe_dump({"multi": [{"turns": ["first", "second"], "expect": ["kb"]}]}))
    with pytest.raises(ValueError, match="one expectation"):
        bench_au.run(path, write=False)


def test_replay_allows_only_a_pause_at_the_keypad_boundary(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(yaml.safe_dump({"single": [], "multi": [
        {"id": str(i), "lang": "en", "turns": ["please block my debit card", followup],
         "expect": ["no_action", "no_action"]}
        for i, followup in enumerate(("Wait, which card?", "Wait, which card 123456?", "yes"))
    ]}))
    result = bench_au.run(path, SimulatedCoreBanking(generate()), KnowledgeBase(SAMPLE_KB),
                          write=False, review=True)
    assert result["unplayed"] == [("1", 1), ("2", 1)]
    assert result["n"] == result["passed"] == 4
    assert "123456" not in bench_au.render(result)
