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
