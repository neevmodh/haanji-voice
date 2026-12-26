"""Zara's model ignores the speed number, so her pace is set with tags; the greeting is short and keeps what it must say."""
import json

import httpx
import pytest

from haanji.dialogue.templates import T, say
from haanji.voice.chunking import sentences
from haanji.voice.elevenlabs import ElevenLabsVoice


def sent(text, model="eleven_v4_turbo", lang="hinglish", **kw):
    got = []

    def answer(req):
        got.append(json.loads(req.content)["text"])
        return httpx.Response(200, content=b"x")
    v = ElevenLabsVoice("k", httpx.Client(base_url="https://x.test", transport=httpx.MockTransport(answer)))
    v.tts_model = model
    v.synthesize(text, lang, **kw)
    list(v.stream(text, lang, kw.get("pace")))
    assert got[0] == got[1]                   # a phone line hears the same delivery as the website
    return got[0]


def test_slowly_is_really_asked_for():
    assert sent("Aapke account mein paise hain.", pace=0.8) == "[slowly] Aapke account mein paise hain."
    assert sent("Aapke account mein paise hain.") == "Aapke account mein paise hain."
    assert "[" not in sent("Aapke account mein paise hain.", model="eleven_flash_v2_5", pace=0.8)


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "mr", "gu"])
def test_the_opening_is_brisk_but_never_the_name(lang):
    first, name, *rest = sentences(say("greeting", lang)) if lang != "en" else [s for s in sentences(say("greeting", "en")) if s != "Namaste!"]
    assert sent(first, lang=lang).startswith("[speaking quickly] ") and not sent(name, lang=lang).startswith("[")
    assert "..." not in T["opener"][lang] and sent(T["opener"][lang], lang=lang).startswith("[speaking quickly] ")


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "mr", "gu"])
def test_the_greeting_is_short_and_complete(lang):
    g = say("greeting", lang)
    assert len(g.split()) <= 22 and "HaanJi" in g and "AI" in g and "AU" in g and g.endswith("?")


def test_old_slow_audio_is_not_used_again():
    from haanji.voice.tts_cache import CachedVoice
    v = ElevenLabsVoice("k")
    c = CachedVoice(v, frozenset())
    old = c._key("x", "hinglish", {"pace": 0.8})
    v.delivery = "tags-2"
    assert c._key("x", "hinglish", {"pace": 0.8}) != old and c._key("x", "hinglish", {}) == CachedVoice(ElevenLabsVoice("k"), frozenset())._key("x", "hinglish", {})
