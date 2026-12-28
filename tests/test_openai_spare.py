"""The spare service: it answers when the first one is out of quota, in the words that service accepts."""
import httpx
import pytest

from haanji.dialogue import limits, services
from haanji.dialogue.fallback import build
from haanji.kb.select import CardSelector

CARDS = [{"id": "gold", "category": "loan", "templates": {"en": "Gold loan."}, "facts": {}}]


class Net:
    def __init__(self, content):
        self.content, self.sent = content, []

    def post(self, url, headers=None, json=None):
        self.sent.append((url, headers, json))
        req = httpx.Request("POST", url)
        if "openai" not in url:
            return httpx.Response(429, headers={"retry-after": "30"}, request=req)
        return httpx.Response(200, json={"choices": [{"message": {"content": self.content}}]}, request=req)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    for k, v in {"LLM_BASE_URL": "https://first.example/v1", "LLM_API_KEY": "a", "LLM_MODEL": "m1", "LLM2_BASE_URL": "https://api.openai.com/v1",
                 "LLM2_API_KEY": "", "LLM2_MODEL": "gpt-6-luna", "OPENAI_API_KEY": "test-key-not-real", "HAANJI_KB_SELECT": "llm", "HAANJI_NLU": "ai"}.items():
        monkeypatch.setenv(k, v)
    limits.clear()
    yield
    limits.clear()


def test_the_spare_picks_the_card_and_the_first_one_rests():
    net = Net('{"card_id": "gold", "confidence": 0.9}')
    s = CardSelector(client=net)
    assert s.select("gold loan rate?", CARDS).card_id == "gold" and s.select("gold loan rate?", CARDS).model == "gpt-6-luna"
    assert sum("first" in url for url, _, _ in net.sent) == 1, "a resting service is not asked again"
    body = net.sent[-1][2]
    assert body["store"] is False and body["max_completion_tokens"] == 300 and not {"temperature", "max_tokens"} & set(body)


def test_understanding_uses_the_spare_too():
    net = Net('{"intent": "balance", "confidence": 0.9, "slots": {}}')
    chain = build()
    for step in chain.steps:
        step._client = net
    assert [s.model for s in chain.steps] == ["m1", "gpt-6-luna"]
    assert chain("how much is in my account").intent == "balance"


def test_the_openai_key_goes_only_to_openai():
    assert services.key_for("LLM2", "https://other.example/v1") == ""
    body = {"temperature": 0, "max_tokens": 5}
    assert services.fit("https://other.example/v1", body) is body
