"""Faults found by the audit of 25 December 2026 that could break a live demo: a yes that names something else, a
finished block that undid itself, callers sharing one demo customer, and replies spoken by two voices."""
import importlib
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from haanji.gate.consent import changed_detail
from haanji.runtime import Runtime


def _two_cards(rt):
    return next(c for c in rt.bank._customers.values() if c["debit_card"] and c["credit_card"]
                and c["debit_card"]["status"] == "ACTIVE" and c["credit_card"].get("status", "ACTIVE") == "ACTIVE")


def _at_the_read_back(first="mera debit card temporary block karo"):
    rt = Runtime.create()
    c = _two_cards(rt)
    e = rt.new_call(c["mobile"])
    e.greet()
    e.handle(first)
    e.handle(c["debit_card"]["last4"])
    r = e.keypad(rt.sms_outbox[e.s.call_id])
    assert e.awaiting == "confirm", r.text
    return rt, e, c


# ------------------------------------------------------------------ a yes that names something else
@pytest.mark.parametrize("words, card, mode", [
    ("yes the credit card", "credit", "temporary"),
    ("haan credit card wala", "credit", "temporary"),
    ("हाँ, क्रेडिट कार्ड", "credit", "temporary"),
    ("haan permanent", "debit", "permanent"),
    ("permanent kar do", "debit", "permanent"),
    ("हो, कायमचं करा", "debit", "permanent"),
    ("હા, કાયમ માટે કરી દો", "debit", "permanent"),
])
def test_a_yes_with_another_card_or_mode_is_read_back_again(words, card, mode):
    rt, e, c = _at_the_read_back()
    r = e.handle(words)
    assert not e.actions and e.awaiting == "confirm" and "CONFIRM" in r.move
    assert e.s.pending.params["card"] == card and e.s.pending.params["mode"] == mode
    done = e.handle("haan kar do")
    assert done.move == "ACT" and e.actions[0]["detail"]["kind"] == card


@pytest.mark.parametrize("words", ["yes tomorrow", "haan kal karna", "haan baad mein", "हाँ, बाद में", "ok next week"])
def test_a_yes_for_later_is_not_a_yes_for_now(words):
    rt, e, c = _at_the_read_back()
    r = e.handle(words)
    assert not e.actions and e.awaiting == "confirm"
    assert "abhi" in r.text.lower() or "अभी" in r.text or "right now" in r.text.lower()
    assert e.handle("haan abhi kar do").move == "ACT"


@pytest.mark.parametrize("words", ["haan", "haan kar do", "yes please", "haan temporary", "yes, the debit card", "haan debit card temporary block kar do",
                                   "haan kal kho gaya tha", "हाँ, कर दो", "હા, કરી દો"])
def test_a_plain_yes_still_runs(words):
    _, e, _ = _at_the_read_back()
    assert e.handle(words).move == "ACT"


def test_another_card_ending_is_not_a_yes():
    _, e, c = _at_the_read_back()
    e.handle(f"yes {c['credit_card']['last4']}")
    assert not e.actions


def test_the_other_channel_or_direction_is_not_a_yes():
    rt, e, c = _at_the_read_back("online transactions band karo")
    e.handle("haan atm band karo")
    assert not e.actions and e.s.pending.params["channel"] == "atm"
    rt, e, c = _at_the_read_back("online transactions band karo")
    e.handle("haan chalu kar do")
    assert not e.actions and e.s.pending.params["enabled"] is True


def test_a_lead_can_still_be_taken_for_tomorrow():
    assert changed_detail("yes tomorrow", "create_lead", {"product": "deposits"}) == {}


# ------------------------------------------------------------------ the web demo: each caller's own records
@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "test-key")
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    from haanji import api as module
    return importlib.reload(module)


def _block(api, c, visitor, mode="temporary"):
    cust = _two_cards(api.rt)
    i = list(api.rt.bank._customers.values()).index(cust)
    r = c.post("/api/calls", json={"customer_index": i, "visitor": visitor}).json()
    cid = r["call_id"]
    say = lambda t, st: c.post(f"/api/calls/{cid}/say", json={"text": t}, headers={"X-HaanJi-State": st}).json()  # noqa: E731
    r = say(f"mera debit card {mode} block karo", r["state"])
    r = old = say(cust["debit_card"]["last4"], r["state"])
    r = c.post(f"/api/calls/{cid}/keypad", json={"digits": api.rt.sms_outbox[cid]}, headers={"X-HaanJi-State": r["state"]}).json()
    if r["awaiting"] != "confirm":
        return cid, old["state"], r, say
    return cid, old["state"], say("haan kar do", r["state"]), say


def test_a_finished_block_survives_a_request_with_an_older_state(api):
    c = TestClient(api.app)
    cid, old, done, say = _block(api, c, "visitor-one-111")
    assert done["move"] == "ACT"
    assert c.get(f"/api/calls/{cid}/ledger", headers={"X-HaanJi-State": old}).status_code == 200
    r = say("mera debit card active hai kya", old)
    assert "block" in r["text"].lower()


def test_one_visitors_permanent_block_does_not_reach_the_next_visitor(api):
    c = TestClient(api.app)
    assert _block(api, c, "visitor-one-111", "permanent")[2]["move"] == "ACT"
    assert _block(api, c, "visitor-two-222")[2]["move"] == "ACT"
    assert _two_cards(api.rt)["debit_card"]["status"] == "ACTIVE"      # the shared records never change


def test_the_same_visitor_calling_again_finds_the_card_blocked(api):
    c = TestClient(api.app)
    _block(api, c, "visitor-one-111", "permanent")
    assert _block(api, c, "visitor-one-111")[2]["move"] != "ACT"


def test_a_call_carries_its_own_records_to_another_server(api):
    c = TestClient(api.app)
    cid, _, done, say = _block(api, c, "visitor-one-111")
    api.calls.clear()
    api.rt.visitor_banks.clear()                       # a cold instance
    assert "block" in say("mera debit card active hai kya", done["state"])["text"].lower()


# ------------------------------------------------------------------ one voice
@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_call_page_has_one_voice_in_streaming_mode():
    """Runs the real app.js and stream-voice.js with a stand-in page, socket and audio player."""
    out = subprocess.run(["node", "tests/js/one_voice.mjs"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stdout + out.stderr


def test_a_streamed_reply_carries_the_newest_state_and_the_specialist_and_typed_words_are_a_turn(monkeypatch):
    from test_hardening import _start
    from test_stt_supervisor import FakeStt, _patch
    api_, _ = _patch(monkeypatch, [FakeStt([], hold=True)])
    c = TestClient(api_.app)
    started = _start(c)
    with c.websocket_connect(f"/api/calls/{started['call_id']}/stream") as ws:
        ws.send_json({"type": "auth", "state": started["state"]})
        ws.send_json({"type": "say", "text": "2 saal ki fd par kitna byaj milega"})
        seen = []
        while not (seen and seen[-1]["type"] == "reply" and seen[-1]["move"] == "ANSWER"):
            seen.append(ws.receive_json())
        ws.send_json({"type": "hangup"})
    reply = seen[-1]
    assert reply["specialist_id"] == "deposits" and reply["specialist"]
    assert any(m["type"] == "heard" for m in seen)
    restored, _ = api_.load_state(api_.rt, reply["state"], started["call_id"])
    assert len(restored.history) >= 3


def test_limits_can_be_raised_for_the_day(monkeypatch):
    for k, v in {"HAANJI_WS_PER_IP": "30", "HAANJI_WS_PER_MINUTE": "60", "HAANJI_VOICE_PER_MINUTE": "300", "HAANJI_MAX_TURNS": "200"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    from haanji import api as module
    m = importlib.reload(module)
    assert (m.WS_MAX_PER_IP, m.WS_PER_MINUTE, m.VOICE_PER_MINUTE, m.MAX_TURNS) == (30, 60, 300, 200)
    for k in ("HAANJI_WS_PER_IP", "HAANJI_WS_PER_MINUTE", "HAANJI_VOICE_PER_MINUTE", "HAANJI_MAX_TURNS"):
        monkeypatch.delenv(k)
    importlib.reload(module)
