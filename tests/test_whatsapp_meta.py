"""WhatsApp straight from Meta: who may post, what is answered, and where our key goes."""
import hashlib
import hmac
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

import haanji.api as api
from haanji import whatsapp
from haanji.voice.sarvam import SttResult

PATH = "/telephony/meta/whatsapp"
ENV = {"WHATSAPP_TOKEN": "tok", "WHATSAPP_PHONE_ID": "111", "WHATSAPP_APP_SECRET": "sec", "WHATSAPP_VERIFY_TOKEN": "word"}


def event(phone_id="111", at=None, **m) -> bytes:
    m = {"id": "w1", "from": "919812345678", "timestamp": str(int(at or time.time())), "type": "text", "text": {"body": "hi"}, **m}
    return json.dumps({"entry": [{"changes": [{"field": "messages", "value": {"metadata": {"phone_number_id": phone_id}, "messages": [m]}}]}]}).encode()


def sig(raw: bytes, key="sec") -> dict:
    return {"x-hub-signature-256": "sha256=" + hmac.new(key.encode(), raw, hashlib.sha256).hexdigest()}


@pytest.fixture
def web(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(api, "chats", whatsapp.Chats())
    sent = []
    monkeypatch.setattr(whatsapp.Meta, "send_text", lambda self, n, t: sent.append(("text", n, t)))
    monkeypatch.setattr(whatsapp.Meta, "send_voice", lambda self, n, a, c: sent.append(("voice", n, c)))
    with TestClient(api.app) as c:
        def post(raw, want=1, **kw):
            r = c.post(PATH, content=raw, headers=kw.get("headers", sig(raw)))
            end = time.time() + 3
            while len(sent) < want and time.time() < end:
                time.sleep(0.01)
            time.sleep(0.05)
            return r
        c.say, c.sent = post, sent
        yield c


def test_the_address_is_confirmed_only_with_the_agreed_word(web):
    ask = {"hub.mode": "subscribe", "hub.challenge": "12345"}
    assert web.get(PATH, params={**ask, "hub.verify_token": "word"}).text == "12345"
    assert web.get(PATH, params={**ask, "hub.verify_token": "other"}).status_code == 403


@pytest.mark.parametrize("gone", list(ENV))
def test_no_line_without_every_setting(web, monkeypatch, gone):
    monkeypatch.delenv(gone)
    assert web.say(event(), want=0).status_code == 503


def test_only_meta_can_post(web):
    raw = event()
    assert web.say(raw, want=0, headers={}).status_code == 403
    assert web.say(raw, want=0, headers=sig(raw, "other")).status_code == 403
    assert web.sent == []


def test_a_message_is_answered_once(web):
    raw = event()
    assert web.say(raw).status_code == 200 and web.say(raw).status_code == 200
    assert len(web.sent) == 1 and web.sent[0][1] == "+919812345678" and "AI assistant" in web.sent[0][2]


def test_a_card_is_never_changed(web):
    web.say(event(text={"body": "block my debit card"}))
    assert "call us" in web.sent[0][2].lower()


def test_a_voice_note_gets_words_and_a_voice_note(web, monkeypatch):
    monkeypatch.setattr(whatsapp.Meta, "fetch", lambda self, i: b"OggS")
    monkeypatch.setattr(whatsapp, "hear", lambda *a: (SttResult("FD ka rate kya hai", "hi-IN", 1.0), None))
    monkeypatch.setattr(whatsapp, "speak", lambda *a: (b"OggS", "opus"))
    web.say(event(type="audio", audio={"id": "9", "mime_type": "audio/ogg; codecs=opus", "voice": True}), want=2)
    assert [x[0] for x in web.sent] == ["text", "voice"] and "percent" in web.sent[0][2]


def test_receipts_other_numbers_old_repeats_and_broken_posts_are_left_alone():
    m = whatsapp.Meta(*ENV.values())
    assert len(m.messages(event())) == 1
    for raw in (event(phone_id="222"), event(at=time.time() - 3600), event(type="reaction"), b"[]", b"no", b'{"entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":"111"},"statuses":[{}]}}]}]}'):
        assert m.messages(raw) == []


def test_our_key_goes_only_to_meta():
    asked = []

    def answer(r):
        asked.append(r.url.host)
        return httpx.Response(200, json={"url": where}) if r.url.host == "graph.facebook.com" else httpx.Response(200, content=b"x")
    m = whatsapp.Meta(*ENV.values(), client=httpx.Client(transport=httpx.MockTransport(answer)))
    for where in ("https://evil.example/x", "https://lookaside.fbsbx.com.evil.example/x", "http://lookaside.fbsbx.com/x", "https://lookaside.fbsbx.com@evil.example/x"):
        assert m.fetch("9") is None
    where = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1"
    assert m.fetch("9") == b"x" and m.fetch("../me") is None
    assert set(asked) == {"graph.facebook.com", "lookaside.fbsbx.com"} and "tok" not in repr(m) and "sec" not in repr(m)


def test_the_reply_has_the_shape_meta_asks_for():
    got = []

    def answer(r):
        got.append((r.url.path, r.read()))
        return httpx.Response(200, json={"id": "77"})
    m = whatsapp.Meta(*ENV.values(), client=httpx.Client(transport=httpx.MockTransport(answer)))
    m.send_voice("+919812345678", b"OggS", "opus")
    assert got[0][0].endswith("/111/media") and b"audio/ogg; codecs=opus" in got[0][1]
    assert json.loads(got[1][1]) == {"messaging_product": "whatsapp", "recipient_type": "individual", "to": "919812345678", "type": "audio", "audio": {"id": "77", "voice": True}}
