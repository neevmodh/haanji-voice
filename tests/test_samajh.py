"""HaanJi Samajh proposes; it never acts, never guesses, and never sees a test sentence in training."""
from __future__ import annotations

import pytest

from haanji.dialogue import samajh
from haanji.dialogue.fallback import FallbackChain
from haanji.dialogue.llm_nlu import Context
from haanji.dialogue.nlu import parse
from haanji.dialogue.samajh import Samajh, sound
from haanji.runtime import Runtime

M = Samajh()


@pytest.mark.parametrize("same", [("card", "कार्ड", "કાર્ડ"), ("khaata", "खाता"), ("loan", "लोन", "લોન")])
def test_one_sound_form_for_every_script(same):
    assert len({sound(w) for w in same}) == 1


@pytest.mark.parametrize("line", ["Us paudhe ke saamne hamara tamatar", "kujh vi kaho", "phir uth lete hain", "",
                                  "दरवाजे पर कोई है", "12345", "asdf qwer"])
def test_background_talk_gets_no_answer(line):
    assert M(line) is None


def test_sentences_the_rules_read_are_left_alone():
    assert parse("block my card").intent == "block_card" and M("block my card") is None


def test_doubt_about_fraud_means_silence(monkeypatch):
    monkeypatch.setattr(M, "scores", lambda t: [("card_channel", 0.8), ("fraud_report", 0.1)])
    assert M("zzz") is None
    monkeypatch.setattr(M, "scores", lambda t: [("card_channel", 0.8), ("fraud_report", 0.01)])
    assert M("zzz").intent == "card_channel"


@pytest.mark.parametrize("line", ["someone zzz my card", "kisi ne zzz card", "किसी ने zzz", "कोणीतरी zzz", "કોઈએ zzz"])
def test_an_unknown_person_is_never_read_as_a_plain_request(monkeypatch, line):
    monkeypatch.setattr(M, "scores", lambda t: [("card_channel", 0.99), ("fraud_report", 0.0)])
    assert M(line) is None
    monkeypatch.setattr(M, "scores", lambda t: [("fraud_report", 0.99)])
    u = M(line)
    assert u is None or u.intent == "fraud_report"


def test_only_intents_that_fit_the_step(monkeypatch):
    monkeypatch.setattr(M, "scores", lambda t: [("block_card", 0.9)])
    assert M.understand("zzz", Context(awaiting="otp")) is None
    assert M.understand("zzz", Context(awaiting="auth")).parse.intent == "block_card"     # it still needs the digits, the code and a yes
    assert M.understand("zzz", Context(awaiting="clarify", pending_intent="balance")) is None


def test_off_by_default_and_a_broken_file_is_no_model(monkeypatch, tmp_path):
    samajh.load.cache_clear()
    monkeypatch.delenv("HAANJI_SAMAJH", raising=False)
    assert samajh.load() is None
    samajh.load.cache_clear()
    monkeypatch.setenv("HAANJI_SAMAJH", "1")
    monkeypatch.setattr(samajh.Samajh, "__init__", lambda self: (_ for _ in ()).throw(ValueError("bad")))
    assert samajh.load() is None
    samajh.load.cache_clear()


def test_what_it_proposes_still_meets_the_gate(monkeypatch):
    m = Samajh()
    monkeypatch.setattr(m, "scores", lambda t: [("block_card", 0.99)])
    rt = Runtime.create()
    e = rt.new_call(next(iter(rt.bank._customers.values()))["mobile"], fallback=FallbackChain([m]))
    e.greet()
    r = e.handle("zzz yyy xxx")
    assert r.move == "VERIFY" and not e.actions        # it asks who is calling; nothing was blocked
    step = [x for x in rt.ledger.events(e.s.call_id) if x["event"] == "llm_turn"][-1]["payload"]
    assert step["model"] == "haanji-samajh" and step["outcome"] == "adopted"
