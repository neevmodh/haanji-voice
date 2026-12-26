"""What went wrong on a real phone call on 26 December 2026, replayed."""
import asyncio
from types import SimpleNamespace

import pytest

from haanji.lang.registry import asked_language
from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession


@pytest.fixture
def call():
    rt = Runtime.create(":memory:")
    c = next(v for v in rt.bank._customers.values() if v["debit_card"] and len(v["savings_accounts"]) == 2)
    e = rt.new_call(c["mobile"])
    e.greet()
    for said in ("mera balance batao", c["debit_card"]["last4"]):
        e.handle(said)
    return e, [a["account_number"][-4:] for a in c["savings_accounts"]]


def test_the_chosen_account_stays_the_chosen_account(call):
    e, (first, second) = call
    assert first in e.handle("First one.").text
    e._account = None                                   # as on the call: "which one?" is asked again
    e.handle("mera balance batao")
    assert e.awaiting == "clarify"
    e._account = first
    assert second in e.handle("Doosra khata.").text
    assert e._account == second
    assert second in e.handle("Sabse bada kharcha kaun sa tha?").text


def test_the_replay_of_the_call_as_it_was_heard(call):
    e, (first, second) = call
    assert e.handle("Kya bana?").move == "CLARIFY"      # "pehla wala", misheard: ask again, never guess
    assert first in e.handle("First one.").text
    assert second in e.handle("Aur dusre card mein.").text
    assert second in e.handle("Sabse bada kharcha kaun sa tha?").text


def test_the_other_account_heard_as_the_other_card(call):
    e, (first, second) = call
    e.handle("First one.")
    r = e.handle("Aur dusre card mein.")
    assert second in r.text and e.awaiting is None


def test_the_other_card_is_still_a_card_when_cards_are_the_subject(call):
    e, _ = call
    e.handle("First one.")
    e.handle("mera debit card status batao")
    assert "₹" not in e.handle("aur dusre card mein").text or e.intents[-1] != "balance"


@pytest.mark.parametrize("said", ["Maru naam Vikaas hai.", "mera naam Vikaas hai", "My name is Vikaas", "મારું નામ વિકાસ છે"])
def test_a_name_is_not_a_product(call, said):
    e, _ = call
    e.handle("First one.")
    r = e.handle(said)
    assert "₹" not in r.text and r.card is None


@pytest.mark.parametrize("said", ["mera naam galat likha hai account mein", "Vikaas account ke baare mein batao"])
def test_other_sentences_with_a_name_keep_their_meaning(call, said):
    e, _ = call
    e.handle("First one.")
    e.handle(said)
    assert e.intents[-1] != "greeting"


class Voice:
    enabled = True

    def synthesize(self, *a, **k):
        return SimpleNamespace(audio_b64="AAAA", codec="mp3")


def test_asking_for_gujarati_switches_the_listener_too_and_hindi_switches_it_back(call):
    e, _ = call
    heard = []

    async def go():
        async def send(_):
            pass
        s = StreamSession(e, Voice(), send, on_language=heard.append)
        await s._run(lambda: e.handle("Gujarati mein baat karo."), "x")
        assert s.caller_lang == "gu"
        await s._run(lambda: e.handle("હિન્દીમાં વાત કરો"), "x")
        assert s.caller_lang is None
    asyncio.run(go())
    assert heard == ["gu", "hi"]


@pytest.mark.parametrize("said,code", [("હિન્દીમાં વાત કરો", "hi"), ("હિન્દી મેં બાત કરો", "hi"), ("ઇંગ્લિશમાં વાત કરો", "en"), ("हिंदीत बोला", "hi")])
def test_the_way_back_works_when_the_listener_writes_another_script(said, code):
    assert asked_language(said) == code
