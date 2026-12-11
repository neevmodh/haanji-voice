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
