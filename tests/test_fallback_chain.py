"""Hosted models that reach their limit are skipped until they may be asked again, and the call goes on without them."""
from __future__ import annotations

import json

import httpx
import pytest

from haanji.dialogue import fallback, limits
from haanji.dialogue.fallback import FallbackChain
from haanji.dialogue.llm_nlu import LlmUnderstanding
from haanji.runtime import Runtime


@pytest.fixture(autouse=True)
def fresh():
    limits.clear()
    yield
    limits.clear()


def hosted(monkeypatch, prefix, respond):
    for k, v in (("BASE_URL", f"https://{prefix.lower()}.test/v1"), ("API_KEY", "k"), ("MODEL", prefix.lower())):
        monkeypatch.setenv(f"{prefix}_{k}", v)
    asked = []

    def handler(req):
        asked.append(json.loads(req.content))
        return respond()
    return LlmUnderstanding(httpx.Client(transport=httpx.MockTransport(handler)), prefix=prefix), asked


def says(intent):
    return lambda: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(
        {"intent": intent, "confidence": 0.9})}}]})


def limited(after="60"):
    return lambda: httpx.Response(429, headers={"retry-after": after})


def test_the_second_model_answers_when_the_first_is_limited(monkeypatch):
    a, asked_a = hosted(monkeypatch, "LLM", limited())
    b, asked_b = hosted(monkeypatch, "LLM2", says("balance"))
    chain = FallbackChain([a, b])
    for _ in range(3):
        u = chain.understand("zzz yyy")
        assert u.parse.intent == "balance" and u.model == "llm2"
    assert len(asked_a) == 1 and len(asked_b) == 3          # refused once, then left alone


def test_a_limited_model_is_asked_again_after_its_rest(monkeypatch):
    a, asked = hosted(monkeypatch, "LLM", limited())
    a.understand("zzz")
    assert limits.resting(a.base, a.model)
    now = limits.time.monotonic()
    monkeypatch.setattr(limits.time, "monotonic", lambda: now + 61)
    a.understand("zzz")
    assert len(asked) == 2


@pytest.mark.parametrize("header,want", [("6", 6), (None, 5), ("soon", 5), ("99999", 900), ("-3", 0)])
def test_rest_time(header, want):
    assert limits.rest("b", "m", header) == want


def test_a_slow_first_model_is_not_followed_by_another(monkeypatch):
    monkeypatch.setattr(fallback, "NEXT_BY_S", -1)
    b, asked = hosted(monkeypatch, "LLM2", says("balance"))
    assert FallbackChain([b]).understand("zzz") is None and not asked


def test_digits_and_secrets_are_masked_for_every_model(monkeypatch):
    b, asked = hosted(monkeypatch, "LLM2", says("balance"))
    b.understand("my otp is 482913 and card 4111111111111111")
    assert "482913" not in json.dumps(asked) and "4111111111111111" not in json.dumps(asked)


def test_a_call_completes_with_every_hosted_model_blocked(monkeypatch):
    a, _ = hosted(monkeypatch, "LLM", limited())
    b, _ = hosted(monkeypatch, "LLM2", limited())
    rt = Runtime.create()
    c = next(iter(rt.bank._customers.values()))
    e = rt.new_call(c["mobile"], fallback=FallbackChain([a, b]))
    e.greet()
    assert e.handle("What is the FD rate for one year?").move == "ANSWER"
    assert e.handle("zzz yyy xxx www").move == "CLARIFY"
    assert e.handle("block my debit card").move == "VERIFY"
    assert e.handle("agent please").move == "TRANSFER"


def test_a_call_with_hosted_models_survives_the_saved_state(monkeypatch):
    """The browser carries the encrypted call: the chain is rebuilt from the settings, never saved (it holds a client)."""
    from haanji.state import dump, load
    hosted(monkeypatch, "LLM", limited())
    hosted(monkeypatch, "LLM2", limited())
    monkeypatch.setenv("HAANJI_NLU", "hybrid")
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"])
    e.greet()
    assert [m.model for m in e._fallback.steps] == ["llm", "llm2"]
    again, _ = load(rt, dump(rt, e), e.s.call_id)
    assert [m.model for m in again._fallback.steps] == ["llm", "llm2"] and "k" == again._fallback.steps[0].key
    monkeypatch.setenv("HAANJI_NLU", "rules")
    assert load(rt, dump(rt, e), e.s.call_id)[0]._fallback is None
