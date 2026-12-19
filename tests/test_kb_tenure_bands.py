"""A deposit asked for by a tenure that is not a round year finds the rate band it falls in."""
import yaml

from haanji.kb.store import KnowledgeBase


def _card(cid, **extra):
    return {"id": cid, "category": "deposits", "aliases": ["fixed deposit", "fd"], "value": {"rate": "1"},
            "unit": "percent_pa", "source": {"doc": "test", "section": cid},
            "say": {"en": "{rate}", "hinglish": "{rate}", "hi": "{rate}"}, **extra}


def test_a_tenure_inside_a_band_finds_that_band(tmp_path):
    path = tmp_path / "kb.yaml"
    path.write_text(yaml.safe_dump({"meta": {"effective_date": "2026-01-01"}, "cards": [
        _card("one_year", tenure_months=12, tenure_bands=[[7, 15]]),
        _card("middle", tenure_months=18, tenure_bands=[[16, 18], [37, 45]]),
        _card("long", tenure_months=60, tenure_bands=[[46, 120]]),
    ]}))
    kb = KnowledgeBase(path)
    assert kb.search("fd for 40 months")[0].card["id"] == "middle"
    assert kb.search("fd for 13 months")[0].card["id"] == "one_year"
    assert kb.search("fd for 4 years")[0].card["id"] == "long"
    assert kb.search("fd for 18 months")[0].card["id"] == "middle"


def test_explicit_nonresident_fd_never_uses_domestic_rate(tmp_path):
    path = tmp_path / "kb.yaml"
    path.write_text(yaml.safe_dump({"meta": {"effective_date": "2026-01-01"}, "cards": [
        _card("domestic", aliases=["fd rate"], tenure_months=12),
        _card("nonresident", aliases=["nre fd"]),
    ]}))
    kb = KnowledgeBase(path)
    assert kb.search("FD rate")[0].card["id"] == "domestic"
    for question in ("NRE FD rate", "NRE FD rate for 12 months"):
        assert [h.card["id"] for h in kb.search(question)] == ["nonresident"]
        assert [c["id"] for c in kb.index_for(question)] == ["nonresident"]
    for question in ("NRO FD rate", "FCNR deposit rate"):
        assert not kb.search(question)
        assert not kb.index_for(question)
