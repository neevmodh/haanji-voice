"""The knowledge base grows only by facts that are in the bank's documents word for word and that a person approved."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from haanji.kb import KnowledgeBase, learn
from haanji.ledger import CallLedger

DOCS = [{"id": "p1", "doc": "Assets KB", "text": "Locker visits are open to every savings customer.\nA locker needs a two year agreement, signed at the branch.\nUp to 3 people can share one locker."},
        {"id": "p2", "doc": "Assets KB", "text": "The locker charges 1,500 rupees a year."}]
SAY = {"en": "Up to 3 people can share one locker.", "hinglish": "Ek locker 3 log tak share kar sakte hain.", "hi": "एक लॉकर 3 लोग तक साझा कर सकते हैं।",
       "mr": "एक लॉकर 3 जणांपर्यंत वापरता येतो.", "gu": "એક લોકર 3 લોકો સુધી વાપરી શકે છે."}
CARD = {"result": "card", "why": "Found in the locker lines.", "card_id": "locker_sharing", "category": "savings", "quotes": ["Up to 3 people can share one locker."], "say": SAY}
Q = "How many people can share a locker?"


@pytest.fixture
def make(monkeypatch, tmp_path):
    path = tmp_path / "docs.json"
    path.write_text(json.dumps(DOCS))
    monkeypatch.setenv("HAANJI_SOURCES", str(path))
    monkeypatch.setenv("CHECK_API_KEY", "k")

    def build(*answers, ledger=None, status=200):
        asked, left = [], list(answers)

        def reply(request):
            asked.append(json.loads(request.content)["messages"][1]["content"])
            return httpx.Response(status, json={"choices": [{"message": {"content": json.dumps(left.pop(0))}}], "usage": {"total_tokens": 9, "prompt_tokens": 8, "completion_tokens": 1}})
        k = learn.Knowledge(ledger or CallLedger(), KnowledgeBase(), lambda: ["Ramesh"], httpx.Client(transport=httpx.MockTransport(reply)))
        return k, asked
    return build


def gap(k, text, lang="en"):
    k.ledger.append("unresolved", {"call_id": "CALL-1", "text": text, "lang": lang})


def one(k):
    return next(r for r in k.state()["items"] if r["key"] == learn.key_of(Q))


def test_a_question_becomes_a_card_only_after_a_person_says_yes(make):
    k, asked = make({"topics": [{"question": Q, "lines": [0, 1]}]}, CARD)
    before = len(k.kb.cards)
    gap(k, "Ramesh here, 2 people one locker?")
    gap(k, "locker mein kitne log aa sakte hain", "hinglish")
    gap(k, "Au.")
    assert k.state()["unsorted"] == 2 and k.sort()["unsorted"] == 0
    assert "Ramesh" not in asked[0] and "2 people" not in asked[0]              # names and digits stay here
    assert (one(k)["times"], one(k)["langs"], one(k)["status"]) == (2, ["en", "hinglish"], "open")
    assert not [h for h in k.kb.search(Q) if h.card.get("learned")]
    k.draft(Q)
    assert one(k)["status"] == "draft" and one(k)["card"]["quote"] == CARD["quotes"][0] and len(k.kb.cards) == before     # a draft is never spoken
    k.approve(learn.key_of(Q))
    hit = k.kb.search(Q)[0].card
    assert hit["id"] == "locker_sharing" and KnowledgeBase.render(hit, "gu") == SAY["gu"] and one(k)["status"] == "live"
    again, _ = make(ledger=k.ledger)                                            # the server starts again
    assert again.kb.by_id("locker_sharing") and again.state()["learned"] == 1
    k.discard(learn.key_of(Q))
    assert not k.kb.by_id("locker_sharing") and len(k.kb.cards) == before and k.ledger.verify()[0]
    assert not make(ledger=k.ledger)[0].kb.by_id("locker_sharing")


@pytest.mark.parametrize("change, why", [
    ({"quotes": ["Up to 9 people can share one locker."]}, "word for word"),
    ({"quotes": []}, "no line"),
    ({"say": {**SAY, "en": "Up to 5 people can share one locker."}}, "not in the quoted"),
    ({"say": {**SAY, "hi": "एक लॉकर लोग साझा कर सकते हैं।"}}, "same in every language"),
    ({"say": {**SAY, "gu": "Ek locker 3 loko vapri shake."}}, "own script"),
    ({"say": {**SAY, "mr": ""}}, "missing"),
    ({"say": {**SAY, "en": "Up to 3 {value} people."}}, "cannot be spoken"),
    ({"card_id": "Locker; DROP"}, "usable name"),
    ({"quotes": ["The locker charges 1,500 rupees a year."], "say": {k: v.replace("3", "1,500") + " fee" for k, v in SAY.items()}}, "rate sheet"),
])
def test_a_draft_that_the_documents_do_not_prove_is_refused_by_code(make, change, why):
    k, _ = make({**CARD, **change})
    k.draft(Q)
    assert one(k)["status"] == "refused" and why in one(k)["refused"], one(k)["refused"]
    with pytest.raises(learn.Refused):
        k.approve(learn.key_of(Q))


@pytest.mark.parametrize("result", ["not_in_files", "conflict", "price"])
def test_what_the_documents_do_not_say_stays_unanswered(make, result):
    k, _ = make({**CARD, "result": result})
    k.draft(Q)
    assert one(k)["status"] == result and one(k)["card"] is None
    with pytest.raises(learn.Refused):
        k.approve(learn.key_of(Q))


def test_a_new_card_never_takes_the_words_of_another(make):
    k, _ = make({**CARD, "card_id": "gold_loan_basics2"})
    first = next(c for c in k.kb.cards if len(c["aliases"][0].split()) >= 3)
    with pytest.raises(learn.Refused, match="already answers"):
        learn.build_card(CARD, first["aliases"][0], [], DOCS, k.kb, "2026-12-28")


def test_a_failed_model_changes_nothing_and_never_rests_the_live_calls(make):
    from haanji.dialogue import limits
    k, _ = make(CARD, status=429)
    with pytest.raises(learn.Refused):
        k.draft(Q)
    assert not k.state()["items"] and not limits.resting(k.base, k.model)


def test_only_a_supervisor_may_see_or_change_the_knowledge(monkeypatch):
    from haanji.api import app
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    monkeypatch.setenv("HAANJI_AGENT_PIN", "2468")
    c, h = TestClient(app), {"x-admin-token": "s3cret"}
    agent = TestClient(app)
    assert agent.post("/api/staff/login", json={"token": "2468"}).json()["role"] == "agent"
    for who in (c, agent):
        assert who.get("/api/knowledge").status_code == 401 and who.get("/knowledge", follow_redirects=False).status_code == 303
        assert who.post("/api/knowledge/draft", json={"question": Q}).status_code == 401 and who.post("/api/knowledge/sort").status_code == 401
        assert who.post("/api/knowledge/abc/approve").status_code == 401 and who.post("/api/knowledge/abc/discard").status_code == 401
    assert c.get("/knowledge", headers=h).status_code == 200 and c.get("/api/knowledge", headers=h).json()["can_draft"] is False
    assert c.post("/api/knowledge/abc/approve", headers=h).status_code == 409
    assert c.post("/api/knowledge/draft", headers=h, json={"question": Q}).status_code == 409
