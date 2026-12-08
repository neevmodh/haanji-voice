import json

import httpx

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.dialogue.engine import CallEngine
from haanji.dialogue.llm_nlu import LlmUnderstanding, validate
from haanji.gate import PolicyGate
from haanji.kb import KnowledgeBase


def llm_returning(payload, seen):
    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def make(monkeypatch, payload, seen):
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    return LlmUnderstanding(client=llm_returning(payload, seen))


def test_validation_rejects_made_up_intents_and_slots():
    assert validate({"intent": "transfer_money"}, "x") is None
    p = validate({"intent": "block_card", "slots": {"card": "platinum", "mode": "permanent", "last4": "9999",
                                                    "cif": "CIF1"}}, "block it")
    assert p.intent == "block_card" and p.slots == {"mode": "permanent"}


def test_model_never_sees_secrets_or_full_numbers(monkeypatch):
    seen = []
    llm = make(monkeypatch, {"intent": "kb_question"}, seen)
    llm("my otp is 445566 and my account 2123456789014521, what's the deal")
    sent = seen[0]["messages"][-1]["content"]
    assert "445566" not in sent and "2123456789014521" not in sent


def test_unknown_phrasing_reaches_the_gate_but_cannot_bypass_it(monkeypatch):
    seen = []
    llm = make(monkeypatch, {"intent": "block_card", "slots": {"card": "debit", "mode": "permanent"}}, seen)
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"], fallback=llm)
    e.greet()
    r = e.handle("someone pinched my wallet with the plastic in it")
    assert seen and r.move == "VERIFY"           # understood, but still needs verification
    assert bank.debit_card(c["cif_id"])["status"] == "ACTIVE"


def test_disabled_or_failing_model_falls_back_quietly(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert LlmUnderstanding()("anything") is None
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    broken = LlmUnderstanding(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    assert broken("anything") is None


def test_knowledge_questions_never_wait_for_the_model(monkeypatch):
    seen = []
    llm = make(monkeypatch, {"intent": "kb_question"}, seen)
    bank = SimulatedCoreBanking(generate())
    c = next(iter(bank._customers.values()))
    e = CallEngine(PolicyGate(bank), KnowledgeBase(), c["mobile"], fallback=llm)
    e.greet()
    r = e.handle("senior citizen ke liye FD rate kya hai")
    assert r.move == "ANSWER" and "7.75" in r.text and not seen
