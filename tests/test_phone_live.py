"""A real phone call: the one-time code goes by SMS to the phone on the line, and a transfer rings a person."""
import asyncio
import re

import httpx
from fastapi.testclient import TestClient

import haanji.api as api
import pytest

from haanji.runtime import Runtime
from haanji.voice.telephony import TwilioBridge, send_sms, transfer_call, twiml


def _mock(seen, body):
    def handler(req):
        seen.append(req)
        return httpx.Response(201, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_send_sms_posts_one_message_to_twilio():
    seen = []
    with _mock(seen, {"sid": "SM1"}) as client:
        assert send_sms("AC1", "secret", "+15550001111", "+919812345678", "123456 is your code", client=client) == "SM1"
    assert str(seen[0].url) == "https://api.twilio.com/2010-04-01/Accounts/AC1/Messages.json"
    assert dict(httpx.QueryParams(seen[0].content.decode())) == {
        "To": "+919812345678", "From": "+15550001111", "Body": "123456 is your code"}


def test_transfer_call_moves_the_live_call_to_the_care_number_with_a_whisper_and_a_fallback():
    seen = []
    with _mock(seen, {"sid": "CA9"}) as client:
        transfer_call("AC1", "secret", "CA9", care="+919800000000", caller_id="+15550001111",
                      whisper_url="https://h.example/telephony/twilio/whisper/abc", client=client)
    assert str(seen[0].url) == "https://api.twilio.com/2010-04-01/Accounts/AC1/Calls/CA9.json"
    xml = dict(httpx.QueryParams(seen[0].content.decode()))["Twiml"]
    assert '<Dial callerId="+15550001111"' in xml
    assert '<Number url="https://h.example/telephony/twilio/whisper/abc">+919800000000</Number>' in xml
    assert xml.index("</Dial>") < xml.index("<Say")        # spoken only if nobody picks up


def test_twiml_carries_the_phone_on_the_line_for_the_sms():
    x = twiml("wss://h/s", "+919000000001", reach="+917000000000")
    assert '<Parameter name="reach" value="+917000000000"/>' in x


def test_demo_webhook_keeps_the_real_phone_as_reach(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("HAANJI_PHONE_DEMO_CUSTOMER", "0")
    r = TestClient(api.app).post("/telephony/twilio/voice",
                                 data={"From": "+15550001111", "To": "+917000000099", "Direction": "outbound-api"})
    assert re.search(r'<Parameter name="reach" value="\+917000000099"/>', r.text)


def test_the_code_goes_by_sms_to_the_phone_on_the_line_and_is_never_logged():
    rt = Runtime.create()
    sent = []
    rt.sms_sender = lambda to, body: sent.append((to, body))
    e = rt.new_call(list(rt.bank._customers.values())[0]["mobile"])
    rt.sms_route[e.s.call_id] = "+917000000000"
    e.gate._otp_delivery(e.s, "482913")
    def logged_now():
        return [ev for ev in rt.ledger.events(e.s.call_id) if ev["event"] == "otp_delivery"]
    for _ in range(200):                     # the text and its ledger record happen on a background thread
        if sent and logged_now():
            break
        asyncio.run(asyncio.sleep(0.01))
    assert rt.sms_outbox[e.s.call_id] == "482913"
    assert sent and sent[0][0] == "+917000000000" and "482913" in sent[0][1]
    assert "not AU Small Finance Bank" in sent[0][1]
    logged = [ev for ev in rt.ledger.events(e.s.call_id) if ev["event"] == "otp_delivery"]
    assert logged and "482913" not in str(logged) and "7000000000" not in str(logged)


def test_a_failing_sms_never_breaks_the_call():
    rt = Runtime.create()

    def boom(to, body):
        raise RuntimeError("twilio down")
    rt.sms_sender = boom
    e = rt.new_call(None)
    rt.sms_route[e.s.call_id] = "+917000000000"
    e.gate._otp_delivery(e.s, "111222")          # must not raise
    assert rt.sms_outbox[e.s.call_id] == "111222"


def test_without_a_route_the_code_stays_simulated():
    rt = Runtime.create()
    sent = []
    rt.sms_sender = lambda to, body: sent.append(to)
    e = rt.new_call(None)
    e.gate._otp_delivery(e.s, "333444")
    assert rt.sms_outbox[e.s.call_id] == "333444" and sent == []


def test_a_transfer_rings_the_care_number_instead_of_hanging_up():
    events = []

    async def ws_send(m):
        events.append(m)

    async def hang():
        events.append("hangup")

    async def transfer(summary):
        events.append(("transfer", summary))

    async def go():
        b = TwilioBridge(ws_send, hang, transfer=transfer, close_after=0)
        b.stream_sid = "MZ1"
        await b.send({"type": "ended", "outcome": "transferred", "summary": "Anjali, verified; asked about card"})
        await b._pending_close
    asyncio.run(go())
    assert events == [("transfer", "Anjali, verified; asked about card")]


def test_a_normal_end_still_hangs_up():
    events = []

    async def hang():
        events.append("hangup")

    async def transfer(summary):
        events.append("transfer")

    async def go():
        b = TwilioBridge(None, hang, transfer=transfer, close_after=0)
        await b.send({"type": "ended", "outcome": "resolved"})
        await b._pending_close
    asyncio.run(go())
    assert events == ["hangup"]


def test_the_whisper_tells_the_agent_who_is_calling_once(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    wid = api.add_whisper("Anjali, verified (tier 2); asked about: block card; transfer: caller asked for a human")
    c = TestClient(api.app)
    r = c.post(f"/telephony/twilio/whisper/{wid}")
    assert r.status_code == 200 and "<Say" in r.text and "Anjali" in r.text
    assert c.post(f"/telephony/twilio/whisper/{wid}").status_code == 404      # used once
    assert c.post("/telephony/twilio/whisper/nope").status_code == 404


@pytest.mark.parametrize("env,reach,want", [({}, "+910000000000", "phone"), ({"HAANJI_PHONE_DETAILS_SMS": "0"}, "+910000000000", False),
                                            ({"HAANJI_PHONE_SMS": "0"}, "+910000000000", False), ({}, "", False), ({"TWILIO_FROM": ""}, "+910000000000", False)])
def test_a_phone_call_offers_texts_only_when_it_can_really_send_them(monkeypatch, env, reach, want):
    """HaanJi must not say "I am sending it" on a line that has no sender, no number or a switched-off setting."""
    import json

    from fastapi.testclient import TestClient
    from haanji.voice.telephony import stream_token
    from test_stt_supervisor import FakeStt, _patch
    for k, v in {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_FROM": "+15550001111", **env}.items():
        monkeypatch.setenv(k, v)
    api, _ = _patch(monkeypatch, [FakeStt([], hold=True)])
    monkeypatch.setattr(api.rt, "sms_sender", None)          # each case starts like a fresh server
    before = set(api.calls)
    with TestClient(api.app).websocket_connect("/telephony/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "MZ1", "customParameters": {
            "from": "+919876543210", "reach": reach, "token": stream_token("tok")}}}))
        ws.receive_json()
        e = api.calls[(set(api.calls) - before).pop()]
        assert e.gate._texts == want and api.rt.sms_route.get(e.s.call_id, "") == reach
