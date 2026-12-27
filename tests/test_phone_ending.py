"""How a real phone call ends. On 27 December 2026 a caller asked for a manager and the line went dead a second later:
the socket closed as soon as the call had ended, which cut the last sentence off and would have dropped a transfer too."""
import base64
import json
import time

import pytest

from haanji.dialogue.templates import say
from haanji.runtime import Runtime
from test_stt_supervisor import FakeStt, _patch

ASK = "Hum apne agent ya manager se ya kisi se baat karwa sakte hain."
QUIET = json.dumps({"event": "media", "media": {"payload": base64.b64encode(b"\xff" * 160).decode()}})


def _line(monkeypatch, said, care):
    """A phone line whose caller says one thing. Returns the api module and the list of transfers dialled."""
    import haanji.voice.telephony as tel
    from fastapi.testclient import TestClient
    for k, v in {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_FROM": "+15550001111",
                 "HAANJI_CARE_NUMBER": care}.items():
        monkeypatch.setenv(k, v)
    api, _ = _patch(monkeypatch, [FakeStt([("final", said, None)], hold=True)])
    dialled, left = [], []
    release = api.ws_release
    monkeypatch.setattr(api, "ws_release", lambda ip: (left.append(1), release(ip)))      # our side let go of the line
    monkeypatch.setattr(tel, "transfer_call", lambda *a, **k: dialled.append((k["care"], "gone" if left else "on the line")))
    ws = TestClient(api.app).websocket_connect("/telephony/twilio/stream")
    return api, ws, dialled


def _start(api, ws):
    from haanji.voice.telephony import stream_token
    before = set(api.calls)
    ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "MZ1", "callSid": "CA1", "customParameters": {
        "from": "+919876543210", "token": stream_token("tok")}}}))
    ws.receive_json()
    return api.calls[(set(api.calls) - before).pop()]


def _until(ws, done, seconds):
    """Keep sending silence, as a real phone does, until `done()` or the time is up."""
    t0 = time.monotonic()
    while not done() and time.monotonic() - t0 < seconds:
        ws.send_text(QUIET)
        time.sleep(0.02)
    return done()


def test_the_caller_is_put_through_only_after_hearing_the_whole_last_sentence(monkeypatch):
    api, line, dialled = _line(monkeypatch, ASK, "+919800000000")
    with line as ws:
        e = _start(api, ws)
        assert _until(ws, lambda: e.ended, 5) and e.outcome == "transferred"
        _until(ws, lambda: bool(dialled), 1.0)
        assert not dialled                                   # the sentence is still playing on the phone
        for n in range(1, 12):                               # Twilio: everything has played
            ws.send_text(json.dumps({"event": "mark", "mark": {"name": f"seq-{n}"}}))
        assert _until(ws, lambda: bool(dialled), 4)          # and the line was still open to move it
    assert dialled == [("+919800000000", "on the line")]


def test_with_no_staff_number_the_caller_is_told_and_the_call_goes_on(monkeypatch):
    api, line, dialled = _line(monkeypatch, ASK, "")
    with line as ws:
        e = _start(api, ws)
        def noted():
            return [x for x in api.rt.ledger.events(e.s.call_id) if x["event"] == "handoff"]
        assert _until(ws, lambda: bool(noted()), 5)
        _until(ws, lambda: False, 0.5)
        assert not e.ended and not dialled
        assert "jod sakti" in " ".join(x["payload"].get("text", "") for x in api.rt.ledger.events(e.s.call_id))
        assert "7.25 percent" in e.handle("1 saal ki FD par kitna byaaj milega").text


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "mr", "gu"])
def test_every_language_can_say_that_nobody_can_be_joined(lang):
    text = say("no_person_now", lang)
    assert text and "{" not in text


def test_the_website_still_hands_over_as_before():
    e = Runtime.create().new_call(None)
    e.greet()
    assert e.handle(ASK).handoff and e.ended and e.outcome == "transferred"
