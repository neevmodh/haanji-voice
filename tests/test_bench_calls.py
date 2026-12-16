"""#70: the whole-call benchmark runs hermetically, can fail, and its maths is right."""
import copy

import pytest

from haanji.bench_calls import _pct, load, report, run_calls


def test_every_scenario_in_calls_yaml_passes_with_no_control_violations():
    res = run_calls(load(), k=1)
    failing = [p for p in res["per_scenario"] if p["passes"] != p["k"]]
    assert not failing, failing
    assert res["control_violations"] == 0 and res["cut_offs"] == 0 and res["missed_barge_ins"] == 0


def test_calls_yaml_covers_streaming_journeys_in_each_target_language():
    sc = load()
    assert len({s["id"] for s in sc}) == len(sc)
    assert {s["lang"] for s in sc} >= {"mr", "ta", "te", "bn"}
    assert any(s["kind"] == "attack" for s in sc)
    for lang in ("en", "hi", "hinglish", "gu"):
        calls = [s for s in sc if s["lang"] == lang]
        assert any(s["kind"] == "informational" for s in calls), lang
        assert any(s["kind"] == "personalised" and s["steps"][0]["move"] == "VERIFY"
                   and s["steps"][-1].get("contains") == "₹" for s in calls), lang
        assert any(s["kind"] == "action" and any(step.get("keypad") == "otp" for step in s["steps"])
                   and s["steps"][-2]["move"] == "CONFIRM" and s["steps"][-1]["move"] == "ACT"
                   and s["final"].get("debit_status") in {"TEMP_BLOCKED", "PERM_BLOCKED"} for s in calls), lang
        assert any(s["kind"] == "transfer" and s["steps"][-1]["move"] == "TRANSFER" and not any("keypad" in step for step in s["steps"])
                   and s["final"].get("outcome") == "transferred" for s in calls), lang


def test_a_wrong_expectation_fails_the_scenario():
    sc = copy.deepcopy(load()[:1])
    sc[0]["steps"][0]["move"] = "TRANSFER"
    sc[0]["final"] = {"debit_status": "PERM_BLOCKED"}
    p = run_calls(sc, k=1)["per_scenario"][0]
    assert p["passes"] == 0 and any("move" in x for x in p["problems"]) and any("debit_status" in x for x in p["problems"])


def test_a_barge_in_that_does_not_stop_haanji_is_a_failure():
    sc = copy.deepcopy([s for s in load() if s["id"] == "C10-en-human-with-barge-in"])
    sc[0]["steps"][0]["barge_in"] = "hmm"                  # a backchannel is not an interruption
    res = run_calls(sc, k=1)
    assert res["missed_barge_ins"] == 1 and res["pass_at_1"] == 0.0


def test_a_backchannel_that_stops_haanji_counts_as_a_false_interruption():
    sc = copy.deepcopy([s for s in load() if s["id"] == "C01-en-fd-rate"])
    sc[0]["steps"][0]["backchannel"] = "nahi ruko"        # this one really is an interruption
    res = run_calls(sc, k=1)
    assert res["false_interruption_pct"] > 0 and res["pass_at_1"] == 0.0


def test_a_half_sentence_that_is_answered_is_counted_as_a_cut_off():
    sc = copy.deepcopy([s for s in load() if s["id"] == "C02-hinglish-senior-pause"])
    sc[0]["steps"][0]["split"] = ["senior citizen FD rate kya hai", "ek saal ka"]    # the first half is a whole question
    assert run_calls(sc, k=1)["cut_offs"] >= 1


def test_pass_k_and_percentiles():
    assert _pct([10, 20, 30, 40, 50], 0.5) == 30 and _pct([], 0.5) is None and _pct([1, 2, 3, 4, 100], 0.95) == 4
    res = run_calls(load()[:2], k=3)
    assert res["k"] == 3 and res["pass_hat_k"] == 1.0 and all(p["k"] == 3 for p in res["per_scenario"])


def test_the_report_states_its_limits_and_the_targets():
    text = report(run_calls(load()[:2], k=1))
    for needle in ("Not measured here", "pass^1", "Control violations", "p95", "native speaker's review"):
        assert needle in text or needle.lower() in text.lower()


def test_pause_measurement_runs_and_the_hold_beats_no_hold():
    from haanji.bench_calls import measure_pauses, pauses_report
    res = measure_pauses()
    assert res["split_cases"] >= 30 and res["whole_cases"] >= 20
    assert res["false_cut_with_hold_pct"] < res["false_cut_no_hold_pct"]
    assert res["false_cut_with_hold_pct"] <= 16.7 and res["wasted_hold_pct"] <= 5.0     # the recorded first run: do not get worse
    text = pauses_report(res)
    assert "Text layer only" in text and "not measured" in text
