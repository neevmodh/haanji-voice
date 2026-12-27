from haanji.bench import simulate_traffic
from haanji.ledger import CallLedger
from haanji.ledger.analytics import compute


def test_analytics_over_demo_traffic():
    led = CallLedger(":memory:")
    n = simulate_traffic(led)
    a = compute(led.events())
    assert a["calls"] == n and led.verify()[0]
    assert 0 < a["containment_pct"] <= 100
    assert a["transfers_by_department"].get("FRAUD")
    assert a["unresolved_count"] >= 8          # the knowledge-gap questions are surfaced
    assert any("locker" in u["text"] for u in a["unresolved_needs"])
    assert a["security"]["events"] >= 1
    assert {"en", "hinglish", "hi", "mr", "gu"} <= set(a["language_mix"])
    assert all(f["calls"] for f in a["friction_by_journey"])


def test_unresolved_text_is_redacted():
    from haanji.runtime import Runtime
    from haanji.bank_sim import SimulatedCoreBanking
    from haanji.bank_sim.synthetic import generate
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    e.handle("my aadhaar 123456789012 locker question")
    a = compute(rt.ledger.events())
    assert a["unresolved_needs"] and "123456789012" not in a["unresolved_needs"][0]["text"]


def test_analytics_endpoint_and_dashboard():
    from fastapi.testclient import TestClient

    from haanji import api
    c = TestClient(api.app)
    c.post("/api/calls", json={"customer_index": 0})
    a = c.get("/api/analytics").json()
    assert "containment_pct" in a and a["ledger_chain_ok"] is True
    assert c.get("/dashboard").status_code == 200


def test_latency_is_scored_against_sarvams_targets_by_percentile():
    from haanji.ledger.analytics import latency_status
    s = latency_status({"stt": {"p50": 100, "p95": 350}, "tts": {"p50": 200, "p95": 500},
                        "first_audio_ms": {"p50": 1500, "p95": 1700}})
    assert s["stt"]["status"] == "good" and s["stt"]["metric"] == "p95"
    assert s["tts"]["status"] == "acceptable"
    assert s["first_audio_ms"]["status"] == "over" and s["first_audio_ms"]["metric"] == "p50"
    assert s["first_audio_ms_p95"]["status"] == "good"
    assert latency_status({}) == {}


def test_compute_reports_latency_vs_targets():
    events = [{"event": "latency", "call_id": "C1", "ts": "t", "payload": {"stt": 300.0, "first_audio_ms": 800}}]
    out = compute(events)
    assert out["latency_vs_targets"]["stt"]["status"] == "good"


def test_turn_taking_counts_and_false_interruption_rate():
    def vm(name, call="C1"):
        return {"event": "voice_metric", "call_id": call, "ts": "t", "payload": {"name": name, "value": 1}}
    events = ([vm("barge_in_server_ms")] * 49 + [vm("false_interruption")] + [vm("backchannel_ignored")] * 7
              + [vm("echo_dropped")] * 2 + [vm("turn_held")] * 3 + [vm("stt_reconnect")])
    t = compute(events)["turn_taking"]
    assert t["interruptions_handled"] == 49 and t["false_interruptions"] == 1
    assert t["false_interruption_pct"] == 2.0 and t["false_interruption_status"] == "acceptable"   # 1 of 50 stops, not under 2
    assert t["backchannels_ignored"] == 7 and t["echo_dropped"] == 2 and t["unfinished_sentences_held"] == 3
    assert t["speech_reconnects"] == 1


def test_turn_taking_is_empty_not_a_crash_without_voice_events():
    t = compute([])["turn_taking"]
    assert t["false_interruption_pct"] is None and t["false_interruption_status"] is None


def test_cost_is_shared_over_the_calls_finished_alone():
    from haanji.ledger.analytics import cost_summary
    c = cost_summary({"est_inr_per_call": 3.0}, {"est_inr_per_call": None, "tokens": 900}, calls=40, resolved=3, transferred=1)
    assert c == {"est_inr_per_call": 3.0, "est_inr_per_resolved_call": 4.0, "tokens_per_call": 22, "ai_priced": False}
    assert cost_summary({"est_inr_per_call": None}, {"est_inr_per_call": None, "tokens": 0}, 0, 0, 0)["est_inr_per_resolved_call"] is None


def test_each_streaming_stage_is_reported():
    events = [{"event": "latency", "call_id": "C1", "ts": "t", "payload": {"listen_ms": 90, "think_ms": 250, "voice_ms": 300, "first_audio_ms": 550}},
              {"event": "turn", "call_id": "C1", "ts": "t", "payload": {"role": "caller", "text": "x", "lang": "en"}}]
    lat = compute(events)["latency_ms"]
    assert [lat[k]["p50"] for k in ("listen_ms", "think_ms", "voice_ms")] == [90, 250, 300]
