"""Only approved fixed sentences are kept as audio; nothing about a caller ever is."""
from __future__ import annotations

import pytest

from haanji.dialogue.templates import T
from haanji.runtime import Runtime
from haanji.voice.chunking import sentences
from haanji.voice.sarvam import SarvamError, TtsResult
from haanji.voice.tts_cache import CachedVoice, fixed_sentences


class Voice:
    tts_model = "m"

    def __init__(self):
        self.said, self.error = [], None

    def speaker_for(self, lang):
        return "s"

    def synthesize(self, text, lang, codec="mp3", **kw):
        if self.error:
            raise self.error
        self.said.append(text)
        return TtsResult(f"audio:{text}", codec, 400.0)


@pytest.fixture(autouse=True)
def empty():
    CachedVoice._memory.clear()
    yield
    CachedVoice._memory.clear()


@pytest.fixture(scope="module")
def fixed():
    return fixed_sentences(Runtime.create().kb)


def test_a_fixed_sentence_is_made_once_for_all_calls(fixed):
    v, line = Voice(), sentences(T["anything_else"]["en"])[0]
    assert CachedVoice(v, fixed, "").synthesize(line, "en").ms == 400.0
    again = CachedVoice(v, fixed, "").synthesize(line, "en")
    assert again.audio_b64 == f"audio:{line}" and again.ms == 0.0 and v.said == [line]


def test_language_format_and_pace_are_kept_apart(fixed):
    v, line = Voice(), sentences(T["anything_else"]["en"])[0]
    c = CachedVoice(v, fixed, "")
    c.synthesize(line, "en"), c.synthesize(line, "hi"), c.synthesize(line, "en", codec="mulaw"), c.synthesize(line, "en", pace=0.8)
    assert len(v.said) == 4


def test_nothing_about_a_caller_is_stored(fixed, tmp_path):
    rt = Runtime.create()
    c = next(x for x in rt.bank._customers.values() if x["debit_card"] and x["loan"] and len(x["savings_accounts"]) == 1)
    e = rt.new_call(c["mobile"])
    v = Voice()
    cache = CachedVoice(v, fixed, str(tmp_path))
    e.greet()
    replies = [e.handle("mera balance batao"), e.handle(c["debit_card"]["last4"]), e.handle("what is my loan emi"),
               e.handle("block my debit card"), e.keypad(rt.sms_outbox.get(e.s.call_id, "0")), e.handle("temporary"), e.handle("haan")]
    for r in replies:
        for s in sentences(r.speak):
            cache.synthesize(s, r.lang)
    kept = " ".join(p.read_text() for p in tmp_path.iterdir()) + " ".join(x.audio_b64 for x in CachedVoice._memory.values())
    first, last4 = c["name"].split()[0], c["debit_card"]["last4"]
    assert kept and first not in kept and last4 not in kept and "BLK-" not in kept and "₹" not in kept
    assert any(first in s for s in v.said)                    # it was spoken, only not stored


def test_it_survives_a_restart_and_a_broken_disk(fixed, tmp_path):
    line = sentences(T["anything_else"]["en"])[0]
    CachedVoice(Voice(), fixed, str(tmp_path)).synthesize(line, "en")
    CachedVoice._memory.clear()
    v = Voice()
    assert CachedVoice(v, fixed, str(tmp_path)).synthesize(line, "en").audio_b64 and not v.said
    CachedVoice._memory.clear()
    assert CachedVoice(v, fixed, "/dev/null/no").synthesize(line, "en").audio_b64


def test_a_failed_sentence_is_not_kept(fixed):
    v, line = Voice(), sentences(T["anything_else"]["en"])[0]
    v.error = SarvamError("busy")
    with pytest.raises(SarvamError):
        CachedVoice(v, fixed, "").synthesize(line, "en")
    v.error = None
    assert CachedVoice(v, fixed, "").synthesize(line, "en").ms == 400.0
