"""Which knowledge base answers: the sample by default, AU's private cards when HAANJI_KB points at them."""
from pathlib import Path

import pytest
import yaml

from haanji.kb import KnowledgeBase
from haanji.kb.store import SAMPLE_KB

AU_KB = Path(__file__).resolve().parents[1] / "data" / "private" / "au_fact_cards.yaml"


def _kb_file(tmp_path, regional_say: bool) -> Path:
    doc = yaml.safe_load(SAMPLE_KB.read_text())
    doc["meta"]["regional_say"] = regional_say
    card = next(c for c in doc["cards"] if c["id"] == "fd_rate_general_1y")
    card["value"] = {"exact": "6.35", "over": "7.1"}
    card["say"] = {k: f"1 year: {{exact}}, longer: {{over}} ({k})" for k in ("en", "hinglish", "hi")}
    p = tmp_path / "kb.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True))
    return p


def test_default_is_the_sample(monkeypatch):
    monkeypatch.delenv("HAANJI_KB", raising=False)
    assert KnowledgeBase().path == SAMPLE_KB


def test_env_selects_another_file(monkeypatch, tmp_path):
    p = _kb_file(tmp_path, regional_say=False)
    monkeypatch.setenv("HAANJI_KB", str(p))
    assert KnowledgeBase().path == p


def test_a_kb_can_refuse_sample_era_regional_sentences(tmp_path):
    kb = KnowledgeBase(_kb_file(tmp_path, regional_say=False))
    card = kb.by_id("fd_rate_general_1y")
    assert "mr" not in card["say"]
    assert "एफडी दर" in card["aliases"]                    # Marathi words still find the card
    assert kb.render(card, "mr") == "1 year: 6.35, longer: 7.1 (hi)"   # Hindi, never a dict or English


def test_benches_never_follow_the_env(monkeypatch, tmp_path):
    monkeypatch.setenv("HAANJI_KB", str(_kb_file(tmp_path, regional_say=False)))
    from haanji import bench
    assert bench.run_grounding()["numbers_checked"] > 0
    assert bench.bench_kb().path == SAMPLE_KB


@pytest.mark.skipif(not AU_KB.exists(), reason="AU's cards live in data/private/ (not in git)")
def test_au_cards_load_and_answer_the_brief():
    kb = KnowledgeBase(AU_KB)
    assert {c["category"] for c in kb.cards} >= {"savings", "current", "deposits", "loans", "mutual_funds",
                                                "insurance", "three_in_one", "cards"}
    for c in kb.cards:
        for lang in ("en", "hinglish", "hi", "mr", "gu"):
            text = kb.render(c, lang)
            assert "{" not in text and "'" not in text[:1], (c["id"], lang)
    hit = lambda q: kb.search(q)[0].card["id"]
    assert hit("senior citizen ke liye 1 saal ki FD ka rate") == "fd_rate_senior_1y"
    assert hit("Royale account minimum balance") == "royale_savings"
    assert hit("Zenith Plus annual fee") == "zenith_plus_card"
    assert hit("personal loan foreclosure charges") == "personal_loan_foreclosure"
    assert "6.35" in kb.render(kb.by_id("fd_rate_general_1y"), "en")
    assert "7.25" in kb.render(kb.by_id("fd_rate_general_3y"), "en")
    for cid in ("health_insurance", "life_insurance"):
        assert "subject matter of solicitation" in kb.render(kb.by_id(cid), "en")
    assert "market risks" in kb.render(kb.by_id("mutual_funds"), "en")
