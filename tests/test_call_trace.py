"""What engineers and staff see of a call: its steps, its cost and the AI summary. No spoken word leaves in a trace, no figure for a summary."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from haanji import desk
from haanji.dialogue import summary
from haanji.ledger import cost, trace
from haanji.ledger.calls import summarise

GOOD = {"why": "The caller wanted the balance.", "done": "HaanJi checked the caller and read it out.", "next": "Nothing is left to do.", "mood": "calm"}

HELP = {**GOOD, "next": "Speak to the caller about the account."}


def ev(seq, at, event, **p):
    return {"seq": seq, "ts": f"2026-12-28T10:00:{at:06.3f}+00:00", "call_id": "CALL-1", "event": event, "payload": {"call_id": "CALL-1", **p}, "hash": "h" * 64}


def voice_call():
    return [ev(1, 0, "session_started"), ev(2, 0.1, "turn", role="agent", move="GREET", lang="en", text="Welcome"), ev(3, 0.2, "latency", first_audio_ms=5, think_ms=2, voice_ms=3),
            ev(4, 10.0, "llm_turn", kind="understand", model="gpt-6-luna", ms=1000, outcome="adopted", tokens_in=1000, tokens_out=100, tokens=1100),
            ev(5, 10.1, "llm_turn", kind="check", model="gpt-6-luna", ms=900, outcome="ok"),
            ev(6, 10.2, "turn", role="caller", intent="balance", lang="en", text="my balance please, I am Asha"),
            ev(7, 10.3, "gate_decision", kind="ALLOW", tool="get_balance", tier=1),
            ev(8, 10.4, "turn", role="agent", move="ANSWER", lang="en", text="Thank you, Asha. It is ₹24,500 in the account ending 4321.", citations=["SIMULATED_CBS"]),
            ev(9, 10.7, "latency", since_last_word_ms=1500, first_audio_ms=1400, think_ms=1150, voice_ms=250, listen_ms=100),
            ev(10, 40, "call_closed", outcome="resolved")]


def test_the_steps_stand_in_the_turn_they_belong_to():
    d = trace.build(voice_call())
    greet, t = d["turns"]
    assert greet["move"] == "GREET" and greet["steps"] == [] and t["asked"] == "Account balance"
    assert [s["name"] for s in t["steps"]] == ["Understand", "Check the reply"] and t["wait_ms"] == 1500 == d["middle_wait_ms"]
    a, b = t["steps"]
    assert (a["from"], a["to"], b["from"], b["to"]) == (9000, 10000, 9200, 10100)          # they ran at the same time
    assert t["checks"][0]["tone"] == "ok" and t["sources"] == ["Simulated bank record"]


def test_the_cost_of_a_call_is_the_sum_of_its_parts_and_matches_the_report():
    evs, d = voice_call(), trace.build(voice_call())
    row, = cost.by_call(evs)
    c = d["cost"]
    assert c["inr"] == round(row["inr"], 3) and c["seconds"] == 40 and c["inr_per_minute"] == round(row["inr_per_minute"], 2)
    assert round(sum(t["models_inr"] for t in d["turns"]), 3) == c["models"] and abs(sum(t["voice_inr"] for t in d["turns"]) - c["speaking"]) < 0.001
    typed = cost.shown([e for e in evs if e["event"] != "latency"])
    assert typed["listening"] == typed["speaking"] == 0 and typed["inr_per_minute"] is None and typed["models"] > 0


def test_the_opentelemetry_trace_holds_no_spoken_word_and_hangs_together():
    out = trace.otlp(voice_call())
    text = json.dumps(out, ensure_ascii=False)
    assert "Asha" not in text and "24,500" not in text and "balance please" not in text
    spans = out["resourceSpans"][0]["scopeSpans"][0]["spans"]
    ids = {s["spanId"] for s in spans}
    assert len(ids) == len(spans) and [s["name"] for s in spans if "parentSpanId" not in s] == ["haanji.call"]
    assert all(s.get("parentSpanId", spans[0]["spanId"]) in ids and int(s["endTimeUnixNano"]) >= int(s["startTimeUnixNano"]) for s in spans)
    assert all(len(s["traceId"]) == 32 and len(s["spanId"]) == 16 for s in spans)


def test_the_model_gets_no_figure_and_no_name():
    said = "\n".join(summary.script(voice_call()))
    assert "[name]" in said and "Asha" not in said and not any(c.isdigit() for c in said)


@pytest.mark.parametrize("bad", [{"done": "It is 24500."}, {"why": "Two lakh rupees were asked for."}, {"next": ""}, {"mood": "angry"}, {"done": "See www.x.com"}, {"done": "[name] rang."}])
def test_words_with_a_figure_or_a_gap_are_refused(bad):
    assert summary.usable(GOOD) is None and summary.usable({**GOOD, **bad})


def test_a_caller_who_waits_for_a_person_is_never_called_finished():
    assert summary.usable(GOOD, waiting=True) and not summary.usable({**GOOD, "next": "Speak to the caller about the missing money."}, waiting=True)


def fake(monkeypatch, answer, status=200):
    asked = []

    def reply(request):
        asked.append(json.loads(request.content))
        return httpx.Response(status, json={"choices": [{"message": {"content": json.dumps(answer)}}], "usage": {"total_tokens": 500, "prompt_tokens": 400, "completion_tokens": 100}})
    monkeypatch.setenv("CHECK_API_KEY", "k")
    monkeypatch.setenv("HAANJI_SUMMARY", "on")
    s = summary.Summariser(httpx.Client(transport=httpx.MockTransport(reply)))
    monkeypatch.setattr(summary, "_shared", s)
    return asked


def handed_over():
    from haanji.api import rt
    e = rt.new_call(None)
    e.greet()
    e.handle("mujhe kisi insaan se baat karni hai")
    return rt, e.s.call_id


def test_a_summary_is_written_once_and_kept_with_the_call(monkeypatch):
    from haanji.api import app
    asked = fake(monkeypatch, HELP)
    rt, cid = handed_over()
    before = summarise(rt.ledger.events(cid))
    c = TestClient(app)
    assert c.post(f"/api/desk/{cid}/summary").json()["summary"]["why"] == GOOD["why"]
    assert c.post(f"/api/desk/{cid}/summary").json()["summary"]["mood"] == "calm" and len(asked) == 1
    item = next(i for i in desk.queue(rt.ledger.events()) if i["call_id"] == cid)
    assert item["ai_summary"]["next"] == HELP["next"] and item["cost"]["model_calls"] >= 1
    after = summarise(rt.ledger.events(cid))
    assert (after["last_at"], after["seconds"]) == (before["last_at"], before["seconds"])           # an old call does not grow
    assert c.get(f"/api/history/{cid}").json()["summary"]["done"] == GOOD["done"] and rt.ledger.verify()[0]


def test_a_refused_or_failed_summary_is_not_shown_and_is_counted(monkeypatch):
    from haanji.dialogue import limits
    asked = fake(monkeypatch, {**GOOD, "done": "HaanJi read 24,500."})
    rt, cid = handed_over()
    assert summary.shared().make(rt.ledger, cid, rt.ledger.events(cid)) is None and len(asked) == 1
    assert rt.ledger.events(cid)[-1]["payload"]["outcome"] == "rejected"
    fake(monkeypatch, GOOD, status=429)
    s = summary.shared()
    assert s.make(rt.ledger, cid, rt.ledger.events(cid)) is None and not limits.resting(s.base, s.model)     # live calls go on asking


def test_only_supervisors_see_traces_and_only_handed_over_calls_are_summarised_on_the_desk(monkeypatch):
    from haanji.api import app
    fake(monkeypatch, GOOD)
    rt, cid = handed_over()
    e = rt.new_call(None)
    e.greet()
    e.handle("what is the FD rate for one year")
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    c, h = TestClient(app), {"x-admin-token": "s3cret"}
    for path in ("/api/trace", f"/api/trace/{cid}", f"/api/trace/{cid}/otlp"):
        assert c.get(path).status_code == 401 and c.get(path, headers=h).status_code == 200, path
    assert c.get("/engineer", follow_redirects=False).status_code == 303 and c.get("/engineer", headers=h).status_code == 200
    assert c.post(f"/api/desk/{cid}/summary").status_code == 401 and c.post(f"/api/history/{cid}/summary").status_code == 404
    assert c.post(f"/api/desk/{e.s.call_id}/summary", headers=h).status_code == 404
    assert c.get("/api/trace/CALL-NONE", headers=h).status_code == 404


def test_a_code_said_aloud_is_not_in_the_record():
    from haanji.api import rt
    c = next(iter(rt.bank._customers.values()))
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle("block my debit card")
    e.handle(c["debit_card"]["last4"])
    code = rt.sms_outbox[e.s.call_id]
    assert e.awaiting == "otp"
    e.handle(f"the code is {code}")
    e.handle(" ".join(code))
    kept = json.dumps([x["payload"] for x in rt.ledger.events(e.s.call_id)]) + str(e.history)
    assert code not in kept and " ".join(code) not in kept and "[CODE]" in kept
    assert "The caller is verified" in "\n".join(summary.script(rt.ledger.events(e.s.call_id)))
