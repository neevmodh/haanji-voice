"""HaanJi on WhatsApp: who may post to it, what a chat answers, and what it never does."""
import base64
import hashlib
import hmac
import itertools
import re
from html import unescape

import httpx
import pytest
from fastapi.testclient import TestClient

import haanji.api as api
from haanji import whatsapp
from haanji.voice.sarvam import SarvamError, SttResult

PATH, SECRET, ids = "/telephony/twilio/whatsapp", "test-secret", itertools.count()


def sign(form: dict, secret: str = SECRET) -> str:
    data = f"https://testserver{PATH}" + "".join(f"{k}{form[k]}" for k in sorted(form))
    return base64.b64encode(hmac.new(secret.encode(), data.encode(), hashlib.sha1).digest()).decode()


@pytest.fixture
def send(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", SECRET)
    monkeypatch.delenv("HAANJI_PHONE_DEMO_CUSTOMER", raising=False)
    monkeypatch.setattr(api, "chats", whatsapp.Chats())
    web, person = TestClient(api.app), list(api.rt.bank._customers.values())[3]

    def go(body="", number="+91" + person["mobile"], **more):
        form = {"From": f"whatsapp:{number}", "Body": body, "NumMedia": "0", "MessageSid": f"SM{next(ids)}", **more}
        r = web.post(PATH, data=form, headers={"x-twilio-signature": sign(form)})
        assert r.status_code == 200, r.text
        return [unescape(x) for x in re.findall(r"<Body>(.*?)</Body>", r.text, re.S)], re.findall(r"<Media>(.*?)</Media>", r.text)
    go.person, go.web = person, web
    return go


def last4(person) -> str:
    return person["savings_accounts"][0]["account_number"][-4:]


def test_only_twilio_can_post(send, monkeypatch):
    form = {"From": "whatsapp:+919812345678", "Body": "hi", "MessageSid": "SMx"}
    assert send.web.post(PATH, data=form).status_code == 403
    assert send.web.post(PATH, data=form, headers={"x-twilio-signature": sign(form, "other")}).status_code == 403
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    assert send.web.post(PATH, data=form, headers={"x-twilio-signature": sign(form)}).status_code == 503


def test_the_first_message_is_welcomed_once(send):
    first, second = send("hi")[0], send("home loan ke liye kya documents chahiye")[0]
    assert len(first) == 1 and "AI assistant" in first[0] and "chat is saved" in first[0] and "call is recorded" not in first[0]
    assert "AI assistant" not in second[0]


def test_a_question_first_gets_the_welcome_and_the_answer(send):
    text = send("what is my balance")[0][0]
    assert "AI assistant" in text and "last four digits" in text


def test_balance_needs_the_digits(send):
    assert "₹" not in send("what is my balance")[0][0]
    assert "₹" in " ".join(send(last4(send.person))[0] + send("the first one")[0])


@pytest.mark.parametrize("ask", ["block my debit card", "mera debit card block kar do", "unblock my credit card", "turn off online payments on my debit card"])
def test_a_card_is_never_changed_in_a_chat(send, ask):
    before = repr(api.rt.bank_for("phone:+91" + send.person["mobile"]).customer(api.rt.bank.cif_for_mobile(send.person["mobile"])))
    said = [send(t)[0][0] for t in (ask, last4(send.person), "debit", "temporary", "yes", "haan")]
    e = api.calls[api.chats.call_of["+91" + send.person["mobile"]]]
    assert not e.actions and e.s._otp_hash is None and e.s.pending is None, said
    assert repr(api.rt.bank_for("phone:+91" + send.person["mobile"]).customer(api.rt.bank.cif_for_mobile(send.person["mobile"]))) == before


def test_the_chat_says_that_cards_need_a_call(send):
    said = [send(t)[0][0] for t in ("block my debit card", last4(send.person))]
    assert any("call us" in t.lower() for t in said), said


def test_a_repeated_message_gets_the_same_reply_and_one_turn(send):
    a = send("FD ka rate kya hai", MessageSid="SM-same")
    turns = len(api.calls[api.chats.call_of["+91" + send.person["mobile"]]].history)
    assert send("FD ka rate kya hai", MessageSid="SM-same") == a
    assert len(api.calls[api.chats.call_of["+91" + send.person["mobile"]]].history) == turns


def test_two_numbers_have_two_chats(send):
    send("what is my balance"), send(last4(send.person))
    other = list(api.rt.bank._customers.values())[5]
    assert "₹" not in send("what is my balance", number="+91" + other["mobile"])[0][0]


def test_too_many_messages_are_dropped(send):
    replies = [send("hi")[0] for _ in range(whatsapp.PER_MINUTE + 2)]
    assert replies[-1] == [] and replies[0]


def note(**more):
    return {"NumMedia": "1", "MediaContentType0": "audio/ogg", "MediaUrl0": "https://api.twilio.com/2010-04-01/x", **more}


def test_a_voice_note_is_answered_in_words_and_in_sound(send, monkeypatch):
    monkeypatch.setattr(whatsapp, "fetch_note", lambda url: b"OggS")
    monkeypatch.setattr(whatsapp, "hear", lambda *a: (SttResult("FD ka rate kya hai", "hi-IN", 1.0), None))
    monkeypatch.setattr(whatsapp, "speak", lambda *a: (b"OggS-reply", "opus"))
    words, sound = send(**note())
    assert "%" in words[0] or "percent" in words[0]
    got = send.web.get(sound[0].replace("https://testserver", ""))
    assert got.content == b"OggS-reply" and got.headers["content-type"] == "audio/ogg"
    assert send.web.get("/telephony/whatsapp/voice/guess.ogg").status_code == 404


def test_a_note_nobody_understood_and_a_picture(send, monkeypatch):
    monkeypatch.setattr(whatsapp, "fetch_note", lambda url: None)
    monkeypatch.setattr(whatsapp, "speak", lambda *a: None)
    assert "voice note" in send(**note())[0][0]
    assert "pictures" in send(**note(MediaContentType0="image/jpeg"))[0][0]


def test_our_key_goes_only_to_twilio():
    asked = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: asked.append(r.url.host) or httpx.Response(200, content=b"x")))
    for bad in ("https://evil.example/x", "http://api.twilio.com/x", "https://api.twilio.com.evil.example/x", "https://api.twilio.com@evil.example/x", ""):
        assert whatsapp.fetch_note(bad, client) is None
    assert whatsapp.fetch_note("https://api.twilio.com/2010-04-01/x", client) == b"x" and asked == ["api.twilio.com"]


def test_a_voice_reply_stops_working_after_ten_minutes():
    c = whatsapp.Chats()
    name = c.keep_voice(b"x", "opus", now=0)
    assert c.voice(name, now=599) and c.voice(name, now=601) is None


def test_no_voice_at_all_still_leaves_the_words(monkeypatch):
    class Dead:
        def synthesize(self, *a, **k):
            raise SarvamError("down")
    monkeypatch.delenv("HAANJI_SPEAKER", raising=False)
    assert whatsapp.speak(Dead(), "hello", "en") is None


def test_the_reply_is_safe_xml():
    assert "<b>" not in whatsapp.twiml("a <b> & c") and "&amp;" in whatsapp.twiml("a <b> & c")
