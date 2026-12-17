"""Getting a real phone onto HaanJi for a demo: who the caller is, and the one-command test call."""
import re

import httpx
from fastapi.testclient import TestClient

import haanji.api as api
from haanji.voice.telephony import place_call


def _from_param(xml: str) -> str:
    return re.search(r'<Parameter name="from" value="([^"]*)"', xml).group(1)


def test_inbound_call_is_identified_by_the_caller(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("HAANJI_PHONE_DEMO_CUSTOMER", raising=False)
    r = TestClient(api.app).post("/telephony/twilio/voice",
                                 data={"From": "+919812345678", "To": "+15550001111", "Direction": "inbound"})
    assert _from_param(r.text) == "+919812345678"


def test_outbound_test_call_is_identified_by_the_person_called(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("HAANJI_PHONE_DEMO_CUSTOMER", raising=False)
    r = TestClient(api.app).post("/telephony/twilio/voice",
                                 data={"From": "+15550001111", "To": "+919812345678", "Direction": "outbound-api"})
    assert _from_param(r.text) == "+919812345678"


def test_demo_setting_puts_an_unknown_phone_on_a_demo_customer(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("HAANJI_PHONE_DEMO_CUSTOMER", "2")
    demo = list(api.rt.bank._customers.values())[2]["mobile"]
    r = TestClient(api.app).post("/telephony/twilio/voice", data={"From": "+919000000001", "Direction": "inbound"})
    assert _from_param(r.text)[-10:] == demo


def test_demo_setting_leaves_a_registered_caller_alone(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("HAANJI_PHONE_DEMO_CUSTOMER", "2")
    own = list(api.rt.bank._customers.values())[5]["mobile"]
    r = TestClient(api.app).post("/telephony/twilio/voice", data={"From": "+91" + own, "Direction": "inbound"})
    assert _from_param(r.text)[-10:] == own


def test_place_call_asks_twilio_to_ring_the_phone_and_fetch_our_webhook():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(201, json={"sid": "CA123", "status": "queued"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        sid = place_call("AC1", "secret", "+15550001111", "+919812345678", "https://haanji.example", client=client)
    assert sid == "CA123"
    req = seen[0]
    assert str(req.url) == "https://api.twilio.com/2010-04-01/Accounts/AC1/Calls.json"
    body = dict(httpx.QueryParams(req.content.decode()))
    assert body == {"To": "+919812345678", "From": "+15550001111",
                    "Url": "https://haanji.example/telephony/twilio/voice", "Method": "POST"}
    assert req.headers["authorization"].startswith("Basic ")


def test_place_call_refuses_a_plain_http_server():
    try:
        place_call("AC1", "secret", "+1", "+91", "http://localhost:8000")
    except ValueError as err:
        assert "https" in str(err)
    else:
        raise AssertionError("expected ValueError")


def test_call_me_explains_missing_settings(monkeypatch, capsys):
    import pytest

    from haanji import cli
    for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("haanji.config.load_env", lambda *a, **k: None)
    with pytest.raises(SystemExit) as err:
        cli.main(["call-me", "+919812345678", "--server", "https://haanji.example"])
    assert "TWILIO_ACCOUNT_SID" in str(err.value)
