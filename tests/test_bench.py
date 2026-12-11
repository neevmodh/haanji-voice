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
