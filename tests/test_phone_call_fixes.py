"""Fixes from a real phone call on 17 Dec 2026: a Punjabi guess for Hinglish, Punjabi number words, and people
talking in the background while HaanJi waited for the keypad code."""
import asyncio
import base64
from types import SimpleNamespace

from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.lang.digits import normalize_spoken_digits
from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession


class _Tts:
    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(text.encode()).decode(), codec="mp3")


def _session():
    rt = Runtime.create(bank=SimulatedCoreBanking(generate()))
    c = next(c for c in rt.bank._customers.values() if c["debit_card"])
    e = rt.new_call(c["mobile"])
    out = []

    async def send(m):
        out.append(m)
    return rt, c, e, out, StreamSession(e, _Tts(), send, rt.ledger)


def _replies(out):
    return [m["text"] for m in out if m["type"] == "reply"]


def test_a_regional_guess_for_a_hinglish_sentence_does_not_switch_the_language():
    async def go():
        rt, c, e, out, s = _session()
        await s.greet()
        s.on_final("Mera card khoh gaya, block karo.", "pa-IN")
        await s.wait()
        return e, out
    e, out = asyncio.run(go())
    assert e.lang == "hinglish" and e.caller_lang == "hinglish"
    assert "Punjabi" not in " ".join(_replies(out))


def test_a_regional_language_in_its_own_script_still_switches():
    async def go():
        rt, c, e, out, s = _session()
        await s.greet()
        s.on_final("ਮੇਰਾ ਕਾਰਡ ਗੁੰਮ ਹੋ ਗਿਆ", "pa-IN")
        await s.wait()
        return s
    assert asyncio.run(go()).e.caller_lang == "pa"


def test_punjabi_number_words_are_digits():
    assert normalize_spoken_digits("Tinn do panj satt").replace(" ", "") == "3257"
    assert normalize_spoken_digits("ikk do tinn chaar").replace(" ", "") == "1234"


def test_background_talk_while_waiting_for_the_keypad_code_is_not_answered_again_and_again():
    async def go():
        rt, c, e, out, s = _session()
        await s.greet()
        s.on_final("mera card kho gaya block karo")
        await s.wait()
        s.on_final(f'mere debit card ke aakhri chaar digit {c["debit_card"]["last4"]} hain')
        await s.wait()
        assert e.awaiting == "otp"
        out.clear()
        for t in ("Kujh vi kaho.", "Ki Delhi se aise saaman paake nahi jaana chahiye.",
                  "Us paudhe ke saamne hamara tamatar.", "Haan, phir uth lete hain."):
            s.on_final(t)
            await s.wait()
        return e, out
    e, out = asyncio.run(go())
    assert len(_replies(out)) <= 1                       # one reminder at most, then quiet until the keypad
    assert e.awaiting == "otp" and e.outcome is None


def test_asking_for_a_new_code_is_still_heard_while_waiting():
    async def go():
        rt, c, e, out, s = _session()
        await s.greet()
        s.on_final("mera card kho gaya block karo")
        await s.wait()
        s.on_final(f'mere debit card ke aakhri chaar digit {c["debit_card"]["last4"]} hain')
        await s.wait()
        s.on_final("Kujh vi kaho.")
        await s.wait()
        out.clear()
        s.on_final("code nahi aaya, dobara bhejo")
        await s.wait()
        return out
    assert _replies(asyncio.run(go()))
