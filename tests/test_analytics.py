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
