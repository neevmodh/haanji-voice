"""#53: "haan" and "hmm" don't interrupt, "nahi" and "ruko" do, HaanJi's own echo is dropped, and a false
interruption is resumed."""
import asyncio
import base64
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from haanji.runtime import Runtime
from haanji.voice.stream import VAD_PHONE, VAD_WEB, SarvamRealtimeStt, StreamSession
from haanji.voice.turns import classify, is_interruption

ROOT = Path(__file__).resolve().parents[1]
SPOKEN = "Aapka card block ho gaya hai. Kya aur kuch madad kar sakti hoon?"


@pytest.mark.parametrize("said", ["haan", "hmm", "ji", "ok", "achha", "haanji", "okay", "Hmm.", "haan haan", "hmmmm",
                                  "हाँ", "हां जी", "हम्म", "अच्छा", "ठीक", "જી", "હા", "हो", "बरं", "yeah", "right"])
def test_backchannels_do_not_interrupt(said):
    assert classify(said) == "backchannel" and not is_interruption(said)


@pytest.mark.parametrize("said", ["nahi", "ruko", "wait", "stop", "no", "रुको", "नहीं", "नाही", "थांबा", "ના", "stop stop",
                                  "haan nahi", "ji ruko"])
def test_negatives_always_interrupt_even_on_the_phone(said):
    assert classify(said, min_words=2) == "interrupt"


@pytest.mark.parametrize("said", ["mera balance batao", "ek minute", "मेरा बैलेंस बताओ", "balance", "card"])
def test_real_words_interrupt_on_the_web(said):
    assert is_interruption(said)


def test_the_phone_wants_two_content_words_not_one():
    assert classify("balance", min_words=2) == "backchannel"
    assert classify("mera balance", min_words=2) == "interrupt"
    assert classify("haan ji balance", min_words=2) == "backchannel"


@pytest.mark.parametrize("said", ["", " ", "a", "."])
def test_a_single_letter_or_nothing_is_noise(said):
    assert classify(said) == "noise"


def test_echo_of_the_sentence_being_spoken_is_dropped_even_when_misheard():
    assert classify("aapka card block ho gaya hai", SPOKEN) == "echo"
    assert classify("aapka card block ho gya hai", SPOKEN) == "echo"
    assert classify("kya aur kuch madad kar sakti hoon", SPOKEN) == "echo"


def test_a_caller_saying_something_else_is_not_echo():
    assert classify("mera balance batao", SPOKEN) == "interrupt"
    assert classify("nahi mujhe credit card ka bill dekhna hai", SPOKEN) == "interrupt"


def test_one_or_two_words_are_never_judged_as_echo():
    assert classify("nahi", "Aapka card block nahi hua hai") == "interrupt"
    assert classify("card block", SPOKEN) == "interrupt"


# ---------------------------------------------------------------- the rules are data, in every language
def test_the_rules_are_yaml_and_cover_every_language():
    doc = yaml.safe_load((ROOT / "data/lang/backchannels.yaml").read_text(encoding="utf-8"))
    for kind in ("backchannel", "negative"):
        assert set(doc[kind]) == {"en", "hinglish", "hi", "mr", "gu"}
        assert all(len(v) >= 3 for v in doc[kind].values())


def test_the_pack_loader_ignores_files_that_are_not_packs():
    from haanji.lang.packs import load_packs
    assert set(load_packs.__wrapped__()) == {"mr", "gu"}


# ---------------------------------------------------------------- inside a call
class Tts:
    def synthesize(self, text, lang, **kw):
        return SimpleNamespace(audio_b64=base64.b64encode(b"x" * 8000).decode(), codec="mulaw")


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def make(**kw):
    rt = Runtime.create()
    e = rt.new_call(None)
    out = []

    async def send(m):
        out.append(m)
    return rt, out, StreamSession(e, Tts(), send, rt.ledger, clock=Clock(), **kw)


def metric(rt, name):
    return [ev["payload"]["value"] for ev in rt.ledger.events() if ev["payload"].get("name") == name]


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 10))


def test_a_backchannel_during_speech_does_not_stop_it_and_is_counted_once():
    async def go():
        rt, out, s = make()
        await s.greet()
        out.clear()
        for t in ("ha", "haan", "haan", "haan ji"):
            await s.on_partial(t)
        return rt, out, s
    rt, out, s = run(go())
    assert out == [] and s.speaking
    assert metric(rt, "backchannel_ignored") == [1]


def test_haanjis_own_voice_coming_back_through_the_mic_does_not_stop_it():
    async def go():
        rt, out, s = make()
        s._spoken = [SPOKEN]
        s.speaking = True
        await s.on_partial("aapka card block ho gaya hai")
        return rt, out
    rt, out = run(go())
    assert out == [] and metric(rt, "echo_dropped") == [1]


def test_the_phone_ignores_a_single_real_word_but_not_a_negative():
    async def go():
        rt, out, s = make(min_words=2)
        s.speaking = True
        await s.on_partial("balance")
        held = list(out)
        await s.on_partial("nahi")
        return held, out
    held, out = run(go())
    assert held == [] and out == [{"type": "stop"}]


def test_speech_that_stops_is_resumed_when_no_words_follow():
    async def go():
        rt, out, s = make(resume_after=0.05)
        await s.greet()
        n = len([m for m in out if m["type"] == "audio"])
        out.clear()
        await s.on_partial("ruko")                     # a cough or a click that the speech model heard as a word
        await asyncio.sleep(0.4)
        return rt, out, n
    rt, out, n = run(go())
    assert out[0] == {"type": "stop"}
    again = [m for m in out if m["type"] == "audio"]
    assert len(again) == n and all(m["mark"] for m in again)
    assert metric(rt, "false_interruption") == [1]


def test_speech_is_not_resumed_when_the_caller_goes_on_to_say_something():
    async def go():
        rt, out, s = make(resume_after=0.1)
        await s.greet()
        out.clear()
        await s.on_partial("ruko")
        s.on_final("mera balance kitna hai", None)
        await s.wait()
        out.clear()
        await asyncio.sleep(0.4)
        return rt, out
    rt, out = run(go())
    assert metric(rt, "false_interruption") == [] and not any(m["type"] == "audio" for m in out)


def test_speech_is_not_resumed_while_the_caller_is_still_talking():
    async def go():
        rt, out, s = make(resume_after=0.15)
        await s.greet()
        out.clear()
        for _ in range(6):                             # partials keep coming: a real interruption in progress
            await s.on_partial("mujhe ek baat poochni hai")
            await asyncio.sleep(0.05)
        return rt, out
    rt, out = run(go())
    assert metric(rt, "false_interruption") == []


# ---------------------------------------------------------------- speech model settings per channel
def test_voice_detection_settings_differ_for_the_web_and_the_phone():
    web = SarvamRealtimeStt("k", **VAD_WEB)._url()
    phone = SarvamRealtimeStt("k", encoding="mulaw", sample_rate=8000, **VAD_PHONE)._url()
    assert "threshold=0.6" in web and "min_speech_duration_ms=120" in web
    assert "threshold=0.7" in phone and "min_speech_duration_ms=200" in phone and "silence_duration_ms=500" in phone


# ---------------------------------------------------------------- the browser
def test_both_browser_clients_use_an_audio_worklet_and_none_uses_the_deprecated_api():
    for f in ("stream-voice.js", "server-voice.js"):
        src = (ROOT / "frontend" / f).read_text()
        assert "createScriptProcessor" not in src and "audioWorklet.addModule" in src
    worklet = (ROOT / "frontend/pcm-worklet.js").read_text()
    assert 'registerProcessor("pcm-capture"' in worklet and "AudioWorkletProcessor" in worklet
    assert re.search(r"/static/pcm-worklet\.js", (ROOT / "frontend/stream-voice.js").read_text())
