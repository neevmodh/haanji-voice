import pytest
import asyncio
import base64
import hashlib
import hmac

from fastapi.testclient import TestClient

from haanji.voice.telephony import TwilioBridge, mobile_from_e164, twiml, valid_signature


def test_signature_check():
    params = {"From": "+919876543210", "CallSid": "CA1"}
    url = "https://x.example/telephony/twilio/voice"
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    sig = base64.b64encode(hmac.new(b"tok", data.encode(), hashlib.sha1).digest()).decode()
    assert valid_signature("tok", url, params, sig)
    assert not valid_signature("tok", url, params, "bad") and not valid_signature("other", url, params, sig)


def test_twiml_and_number():
    x = twiml("wss://h/telephony/twilio/stream", '+91"98')
    assert "<Stream url=\"wss://h/telephony/twilio/stream\">" in x and "value='+91\"98'" in x
    assert mobile_from_e164("+91 98765-43210") == "9876543210" and mobile_from_e164("123") is None


def test_bridge_maps_events_and_clears_on_barge_in():
    sent = []

    async def ws_send(m):
        sent.append(m)

    async def hang():
        sent.append("hangup")

    async def go():
        b = TwilioBridge(ws_send, hang)
        b.stream_sid = "MZ1"
        await b.send({"type": "audio", "audio_b64": "AAA", "codec": "mulaw"})
        await b.send({"type": "audio", "audio_b64": None, "text": "x"})
        await b.send({"type": "stop"})
        await b.send({"type": "heard", "text": "never forwarded"})
    asyncio.run(go())
    assert sent == [{"event": "media", "streamSid": "MZ1", "media": {"payload": "AAA"}},
                    {"event": "clear", "streamSid": "MZ1"}]


def test_dtmf_collects_until_hash():
    b = TwilioBridge(None, None)
    assert [b.digit(d) for d in "1234"] == [None] * 4
    assert b.digit("#") == "1234" and b.dtmf == ""
    assert b.digit("#") is None            # nothing collected, nothing sent


def test_webhook_returns_twiml_and_rejects_bad_signature(monkeypatch):
    from haanji.api import app
    c = TestClient(app)
    r = c.post("/telephony/twilio/voice", data={"From": "+919876543210"}, headers={"host": "h.example"})
    assert r.status_code == 200 and "wss://h.example/telephony/twilio/stream" in r.text
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    assert c.post("/telephony/twilio/voice", data={"From": "+91"}, headers={"host": "h.example"}).status_code == 403


def test_stream_token_roundtrip_expiry_and_tampering():
    from haanji.voice.telephony import stream_token, valid_stream_token
    t = stream_token("secret", now=1000.0)
    assert valid_stream_token("secret", t, now=1000.0 + 60)
    assert not valid_stream_token("secret", t, now=1000.0 + 500)          # expired
    assert not valid_stream_token("other", t, now=1000.0 + 60)            # wrong secret
    exp, mac = t.split(".")
    assert not valid_stream_token("secret", f"{int(exp) + 9999}.{mac}", now=1000.0)   # expiry changed
    assert not valid_stream_token("secret", "", now=1000.0) and not valid_stream_token("secret", "x.y")


def test_twiml_carries_the_token_as_a_parameter():
    from haanji.voice.telephony import twiml
    assert 'name="token" value="abc"' in twiml("wss://h/s", "+911", "abc")
    assert "token" not in twiml("wss://h/s", "+911")


def test_a_phone_stream_without_a_valid_token_is_refused_4401(monkeypatch):
    import json
    from fastapi.testclient import TestClient
    from test_stt_supervisor import FakeStt, _patch
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    api, _ = _patch(monkeypatch, [FakeStt([], hold=True)])
    c = TestClient(api.app)
    with c.websocket_connect("/telephony/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "MZ1",
                                                            "customParameters": {"from": "+919876543210", "token": "bad"}}}))
        try:
            ws.receive_json()
            raise AssertionError("expected the socket to close")
        except Exception as err:
            assert "4401" in repr(err) or getattr(err, "code", None) == 4401


def test_a_hosted_site_without_the_twilio_key_has_no_phone_line(monkeypatch):
    """The second site answered unsigned requests: a stranger could have opened a phone stream and spent speech credits."""
    from starlette.websockets import WebSocketDisconnect
    from haanji.api import app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    c = TestClient(app)
    assert c.post("/telephony/twilio/voice", data={"From": "+919876543210"}).status_code == 503
    with c.websocket_connect("/telephony/twilio/stream") as ws, pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_json()
    assert closed.value.code == 4401
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    assert c.post("/telephony/twilio/voice", data={"From": "+919876543210"}).status_code == 403      # with a key: signed requests only
