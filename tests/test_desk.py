from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from haanji import desk
from haanji.runtime import Runtime


def transferred_call(rt, text="mujhe kisi insaan se baat karni hai"):
    e = rt.new_call(None)
    e.greet()
    e.handle(text)
    return e.s.call_id


def test_queue_context_and_lifecycle():
    rt = Runtime.create()
    cid = transferred_call(rt)
    items = desk.queue(rt.ledger.events())
    assert items[0]["call_id"] == cid and items[0]["status"] == "queued" and items[0]["summary"]
    desk.record(rt.ledger, items, cid, "accept", "a1")
    items = desk.queue(rt.ledger.events())
    assert items[0]["status"] == "accepted"
    with pytest.raises(ValueError):
        desk.record(rt.ledger, items, cid, "accept", "a2")      # already taken
    desk.record(rt.ledger, items, cid, "resolve", "a1", "called back")
    items = desk.queue(rt.ledger.events())
    assert items[0]["status"] == "resolved" and items[0]["history"][-1]["note"] == "called back"
    with pytest.raises(ValueError):
        desk.record(rt.ledger, items, cid, "resolve", "a1")
    with pytest.raises(LookupError):
        desk.record(rt.ledger, items, "nope", "accept", "a1")


def test_fraud_goes_first_and_wait_is_measured():
    rt = Runtime.create()
    a = transferred_call(rt)
    rt.ledger.append("handoff", {"call_id": "CALL-FRAUD", "department": "FRAUD", "reason": "suspected fraud reported",
                                 "frustration": 0.2, "verified": True, "summary": "x"})
    items = desk.queue(rt.ledger.events(), datetime.now(timezone.utc) + timedelta(seconds=90))
    assert items[0]["call_id"] == "CALL-FRAUD" and items[0]["department"] == "FRAUD"
    assert items[1]["call_id"] == a and 85 <= items[1]["waiting_s"] <= 100
    assert desk.stats(items)["queued"] == 2


def test_desk_api_is_staff_only_when_token_set(monkeypatch):
    from haanji.api import app
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    c = TestClient(app)
    assert c.get("/api/desk/queue").status_code == 401
    assert c.get("/api/desk/queue", headers={"x-admin-token": "s3cret"}).status_code == 200
    assert c.post("/api/desk/zzz/accept", json={}, headers={"x-admin-token": "s3cret"}).status_code == 404


def test_the_queue_item_carries_a_timeline_built_from_the_ledger():
    rt = Runtime.create()
    cid = transferred_call(rt)
    item = desk.queue(rt.ledger.events())[0]
    assert item["call_id"] == cid and item["timeline"]
    assert item["timeline"][0].startswith("HaanJi: GREET")
    assert any(s.startswith("caller asked:") for s in item["timeline"])
    assert any(s.startswith("gate:") for s in item["timeline"]) or any(s.startswith("HaanJi: TRANSFER") for s in item["timeline"])
    assert all(len(s) < 120 for s in item["timeline"])           # no free text from the caller


def test_pick_up_target_agent_and_handling_time():
    t0 = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    def ev(name, cid, at, **p):
        return {"event": name, "call_id": cid, "ts": (t0 + timedelta(seconds=at)).isoformat(), "payload": {"call_id": cid, **p}}
    events = [ev("handoff", "A", 0, department="CARDS", reason="asked"), ev("handoff", "B", 0, department="FRAUD", reason="fraud reported"),
              ev("handoff", "C", 0, department="LOANS", reason="asked"),
              ev("desk_action", "A", 40, action="accept", agent="Asha"), ev("desk_action", "B", 90, action="accept", agent="Ravi"),
              ev("desk_action", "A", 160, action="resolve", agent="Asha", note="done")]
    items = {i["call_id"]: i for i in desk.queue(events, t0 + timedelta(seconds=400))}
    a, b, c = items["A"], items["B"], items["C"]
    assert (a["agent"], a["answered_s"], a["handled_s"], a["late"]) == ("Asha", 40, 120, False)
    assert b["target_s"] == 60 and b["late"] and b["handled_s"] is None        # urgent: 90 s is too slow
    assert c["late"] and c["agent"] is None and c["waiting_s"] == 400
    s = desk.stats(list(items.values()))
    assert (s["in_time_pct"], s["avg_handled_s"], s["late_now"]) == (50, 120, 1)
