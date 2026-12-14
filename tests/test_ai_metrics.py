"""#65: every model call leaves exactly one `llm_turn` event, and analytics turn those events into the numbers
the dashboard's "AI usage and guardrails" panel shows."""
import pytest

from haanji.ledger.analytics import ai_usage, compute
from test_contextual_understanding import FakeLlm, call as understanding_call
from test_kb_select import FakeSelector, call as select_call, events as select_events
from test_phrasing import BALANCE, Provider, turns as phrase_turns, verified_call


def count(rt, e, kind=None):
    return [ev["payload"] for ev in rt.ledger.events(e.s.call_id)
            if ev["event"] == "llm_turn" and (kind is None or ev["payload"].get("kind") == kind)]


# ------------------------------------------------------------------ exactly one event per call
@pytest.mark.parametrize("answer,kw", [("balance", {}), (None, {}), ("balance", {"confidence": 0.3}), ("not_an_intent", {})])
def test_one_understanding_call_leaves_one_event(answer, kw):
    rt, e, _ = understanding_call(FakeLlm(answer, **kw), verified=False)
    before = len(count(rt, e, "understand"))
    e.handle("kuch aur hi bol raha hoon yaar")           # the rules do not know it, so the model is asked once
    assert len(count(rt, e, "understand")) - before == 1


@pytest.mark.parametrize("sel", [FakeSelector("fd_rate_general_1y"), FakeSelector(none=True), FakeSelector(raises=True),
                                 FakeSelector("no_such_card"), FakeSelector("fd_rate_general_1y", confidence=0.2)])
def test_one_selection_call_leaves_one_event(sel):
    rt, e = select_call(sel)
    e.handle("what happens if I break my fixed deposit early")
    assert len(sel.asked) == 1 and len(select_events(rt, e)) == 1


@pytest.mark.parametrize("answer", ["garbage with no placeholders", RuntimeError])
def test_one_phrasing_attempt_leaves_one_event(monkeypatch, answer):
    out = answer if isinstance(answer, str) else __import__("httpx").ConnectError("down")
    rt, e, c = verified_call(Provider(out).phraser(monkeypatch))
    before = len(phrase_turns(rt, e))
    e.handle("mera balance batao")
    assert len(phrase_turns(rt, e)) - before == 1


# ------------------------------------------------------------------ analytics on synthetic events
def ev(call, kind, **p):
    return {"event": "llm_turn", "call_id": call, "payload": {"kind": kind, **p}}


def turn(call):
    return {"event": "turn", "call_id": call, "payload": {"role": "caller"}}


def test_ai_usage_on_synthetic_events():
    events = [turn("c1"), turn("c1"), turn("c2"), turn("c3"),
              ev("c1", "understand", outcome="adopted", changed=True, ms=600, tokens=1000),
              ev("c1", "understand", outcome="low_confidence", changed=False, ms=800, tokens=1000),
              ev("c2", "phrase", verdict="accepted", reason="", ms=300, tokens=200),
              ev("c2", "phrase", verdict="rejected", reason="template: digit written by the model", ms=350, tokens=200),
              ev("c2", "kb_select", outcome="timeout", ms=1200, lexical=[], chosen=None, reason="http 429"),
              ev("c2", "kb_select", outcome="selected", ms=700, lexical=[["other_card", 0.9]], chosen="fd_premature")]
    a = ai_usage(events, price_per_1k_inr=0.5)
    assert a["llm_calls"] == 6 and a["calls_using_llm"] == 2
    assert a["pct_calls_using_llm"] == 66.7 and a["llm_calls_per_call"] == 2.0
    assert a["by_kind"]["understand"] == {"calls": 2, "ok": 1, "rejected": 1, "timeout": 0, "changed": 1,
                                          "ms_p50": 600.0, "ms_p95": 600.0, "tokens": 2000}
    assert a["by_kind"]["phrase"]["changed"] == 1 and a["by_kind"]["phrase"]["rejected"] == 1
    assert a["by_kind"]["select"]["timeout"] == 1 and a["by_kind"]["select"]["changed"] == 1
    assert a["rejections_by_reason"] == {"low_confidence": 1, "template": 1}
    assert a["rejection_rate_pct"] == 33.3
    assert a["tokens"] == 2400 and a["est_inr_per_call"] == round(2.4 * 0.5 / 3, 4)


def test_no_model_means_empty_panel_not_a_crash():
    a = compute([turn("c1")])["ai"]
    assert a["llm_calls"] == 0 and a["by_kind"] == {} and a["est_inr_per_call"] is None


def test_the_dashboard_panel_renders_with_seeded_traffic(tmp_path):
    from haanji.bench import simulate_traffic
    from haanji.ledger import CallLedger
    led = CallLedger(str(tmp_path / "l.sqlite"))
    simulate_traffic(led)
    a = compute(led.events())["ai"]
    assert a["llm_calls"] > 0 and a["by_kind"]["understand"]["ms_p50"]
    html = (__import__("pathlib").Path(__file__).resolve().parents[1] / "frontend/dashboard.html").read_text()
    assert 'id="ai"' in html and "renderAi(a)" in html and "AI usage and guardrails" in html
