"""What the caller hears after a transfer: nothing when a person answered, an apology in their language when nobody did."""
import base64
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from haanji import api, desk
from haanji.dialogue.templates import say
from haanji.voice.telephony import transfer_call, was_answered


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    seen = []
    monkeypatch.setattr(api.rt.ledger, "append", lambda ev, p: seen.append((ev, p)))
    made = SimpleNamespace(audio_b64=base64.b64encode(b"sound").decode(), codec="mp3", voice="")
    monkeypatch.setattr(api, "turn_voice", SimpleNamespace(synthesize=lambda text, lang: made))
    return TestClient(api.app), seen


def test_answered_means_the_two_were_put_through():
    assert was_answered({"DialCallStatus": "completed", "DialBridged": "true"})
    assert not was_answered({"DialCallStatus": "completed", "DialBridged": "false"})
    assert not was_answered({"DialCallStatus": "no-answer"}) and not was_answered({})


def test_an_answered_transfer_ends_without_another_word(client):
    c, seen = client
    tid = api._remember_transfer("c1", "gu")
    r = c.post(f"/telephony/twilio/after/{tid}", data={"DialCallStatus": "completed", "DialBridged": "true"})
    assert "<Say" not in r.text and "<Play" not in r.text and "<Hangup/>" in r.text
    assert seen == [("transfer_result", {"call_id": "c1", "answered": True, "status": "completed"})]


def test_nobody_answered_is_said_in_haanjis_own_voice_once_on_the_desk(client):
    c, seen = client
    tid = api._remember_transfer("c2", "mr")
    for _ in range(2):
        r = c.post(f"/telephony/twilio/after/{tid}", data={"DialCallStatus": "no-answer", "DialBridged": "false"})
    assert f"/telephony/twilio/sorry/{tid}</Play>" in r.text and len(seen) == 1
    assert c.get(f"/telephony/twilio/sorry/{tid}").content == b"sound"


def test_without_a_voice_twilio_says_it(client, monkeypatch):
    def fail(*a):
        raise RuntimeError
    monkeypatch.setattr(api, "turn_voice", SimpleNamespace(synthesize=fail))
    r = client[0].post(f"/telephony/twilio/after/{api._remember_transfer('c3', 'gu')}", data={"DialCallStatus": "busy"})
    assert 'language="hi-IN"' in r.text and say("care_busy", "hi") in r.text


def test_unknown_or_unsigned_reports_are_refused(client, monkeypatch):
    assert client[0].post("/telephony/twilio/after/nope", data={}).status_code == 404
    assert client[0].get("/telephony/twilio/sorry/nope").status_code == 404
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "t")
    assert client[0].post(f"/telephony/twilio/after/{api._remember_transfer('c4', 'en')}", data={}).status_code == 403


def test_the_dial_asks_us_what_to_do_afterwards():
    sent = {}

    class Twilio:
        def post(self, url, **kw):
            sent.update(kw)
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None, text="", json=lambda: {})
    transfer_call("AC1", "t", "CA1", care="+910000000001", caller_id="+910000000002", whisper_url="https://x/w", after_url="https://x/a", client=Twilio())
    assert 'action="https://x/a"' in str(sent)


def test_the_desk_marks_an_unanswered_transfer():
    ts = "2026-12-29T10:00:00+00:00"
    packet = {"event": "handoff", "call_id": "c9", "ts": ts, "payload": {"call_id": "c9", "department": "CUSTOMER_CARE", "reason": "asked"}}
    rows = [packet, {"event": "transfer_result", "call_id": "c9", "ts": ts, "payload": {"call_id": "c9", "answered": False}}]
    got = desk.queue(rows)
    assert got and got[0]["callback"] is True and desk.queue(rows[:1])[0]["callback"] is False
