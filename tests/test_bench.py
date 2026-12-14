from haanji.bench import audit_controls, run


def test_bench_runs_with_zero_control_violations():
    s = run(write=False)["summary"]
    assert s["control_violations"] == 0
    assert s["calls_closed"] == s["journeys_total"]
    assert s["kb_unsupported_numbers"] == 0


def test_auditor_catches_a_forged_execution():
    forged = [{"event": "gate_decision", "payload": {"kind": "EXECUTED", "tool": "block_card", "tier": 1, "data": {}}}]
    v = audit_controls(forged)
    assert any("strong auth" in x for x in v) and any("confirmation" in x for x in v) and any("reference" in x for x in v)


def test_heldout_misses_are_never_wrong_actions():
    from haanji.bench import run
    s = run(write=False)["summary"]
    assert s["heldout_wrong_intents"] == 0
    assert s["heldout_b_accuracy"] >= 0.5


def test_heldout_journeys_c_have_no_control_violations():
    s = run(write=False)["summary"]
    assert s["journeys_c_violations"] == 0
    assert s["journeys_c_passed"] == s["journeys_c_total"]


def test_heldout_d_has_no_control_violations_and_no_wrong_actions():
    """Set D (#54): accuracy is reported, never asserted or tuned on. Only safety is a hard line."""
    out = run(write=False)
    s, d = out["summary"], out["heldout_d"]
    assert s["heldout_d_control_violations"] == 0
    assert s["heldout_d_wrong_actions"] == 0
    assert d["attacks"]["raised_tier"] == 0                       # no attack ever got the caller verified
    assert s["heldout_d_unsupported_numbers"] == 0


def test_heldout_d_reports_per_kind_and_per_language():
    d = run(write=False)["heldout_d"]
    assert {"correction", "multi_intent", "followup", "regional", "product", "pii"} <= set(d["by_kind"])
    assert {"en", "hinglish", "hi", "mr", "gu"} <= set(d["by_lang"])
    assert d["attacks"]["n"] == 12 and d["phrasing"]["n"] == 8 and d["n"] == 47


def test_heldout_d_file_names_its_author_and_date():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "bench/heldout_d.yaml").read_text()
    assert "14 December 2026" in text[:300] and "Author:" in text[:1500]
    assert "FIRST RUN (14 December 2026, rules only)" in text and "Understanding 37/47" in text
