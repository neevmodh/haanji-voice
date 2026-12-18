"""More Indian languages through Sarvam: all 22 scheduled languages are heard, and seven more are spoken in the
caller's own language by translating HaanJi's approved reply (Mayura) and speaking it (Bulbul)."""
import json

import httpx
import pytest

from haanji.lang.registry import LANGS, SPOKEN_BY_TRANSLATION, detect_indic, from_sarvam, reply_language, stt_plan
from haanji.lang.translate import Translator
from haanji.runtime import Runtime


SCHEDULED = ["as-IN", "bn-IN", "brx-IN", "doi-IN", "gu-IN", "hi-IN", "kn-IN", "kok-IN", "ks-IN", "mai-IN", "ml-IN",
             "mni-IN", "mr-IN", "ne-IN", "od-IN", "pa-IN", "sa-IN", "sat-IN", "sd-IN", "ta-IN", "te-IN", "ur-IN"]


def test_every_scheduled_language_sarvam_hears_is_known():
    for code in SCHEDULED + ["en-IN"]:
        assert from_sarvam(code) in LANGS, code
    assert len({l.sarvam for l in LANGS.values()}) == 23


def test_languages_without_a_voice_are_heard_by_translation_and_answered_in_hindi():
    assert stt_plan("ur") == ("translate", "ur-IN")
    assert reply_language("ur", {"en", "hinglish", "hi", "mr", "gu"}) == "hi"
    assert reply_language("ne", {"en", "hinglish", "hi", "mr", "gu"}) == "hi"


def test_scripts_of_the_new_languages_are_recognised():
    assert detect_indic("میرا کارڈ گم ہو گیا ہے") == "ur"
    assert detect_indic("ᱤᱧ ᱠᱟᱨᱰ") == "sat"


def test_the_seven_spoken_by_translation_are_the_ones_bulbul_can_voice():
    assert SPOKEN_BY_TRANSLATION == {"pa", "bn", "or", "ta", "te", "kn", "ml"}


def _translator(reply: str, seen=None):
    def handler(req):
        if seen is not None:
            seen.append(json.loads(req.content))
        return httpx.Response(200, json={"translated_text": reply})
    return Translator(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler), base_url="https://x"))


def test_translation_is_used_only_when_every_number_survives():
    seen = []
    t = _translator("உங்கள் கார்டு 4821 தடுக்கப்பட்டது. குறிப்பு BLK-77120.", seen)
    assert t.translate("Your card ending 4821 is blocked. Reference BLK-77120.", "en", "ta").startswith("உங்கள்")
    assert seen[0]["target_language_code"] == "ta-IN" and seen[0]["numerals_format"] == "international"
    lost = _translator("உங்கள் கார்டு தடுக்கப்பட்டது.")
    assert lost.translate("Your card ending 4821 is blocked.", "en", "ta") is None


def test_translation_is_cached():
    seen = []
    t = _translator("வணக்கம்", seen)
    t.translate("Hello", "en", "ta")
    t.translate("Hello", "en", "ta")
    assert len(seen) == 1


class _Fake:
    def __init__(self):
        self.calls = []

    def translate(self, text, src, dst):
        self.calls.append((src, dst))
        return f"<{dst}> {text}"


def test_a_tamil_caller_hears_the_reply_in_tamil_and_the_record_keeps_both():
    rt = Runtime.create()
    fake = _Fake()
    e = rt.new_call(None, translator=fake)
    r = e.handle("What is the FD rate for senior citizens?", lang_hint="ta")
    assert r.lang == "ta" and r.text.startswith("<ta>")
    assert "Tamil" in r.text                                   # the one-time note says replies are translated
    turn = [ev for ev in rt.ledger.events(e.s.call_id) if ev["event"] == "turn" and ev["payload"]["role"] == "agent"][-1]
    assert turn["payload"]["lang"] == "ta" and turn["payload"]["translated_from"] == "en"


def test_an_urdu_caller_is_answered_in_hindi_without_translation():
    rt = Runtime.create()
    fake = _Fake()
    e = rt.new_call(None, translator=fake)
    r = e.handle("What is the FD rate for senior citizens?", lang_hint="ur")
    assert r.lang == "hi" and fake.calls == []


def test_without_a_translator_nothing_changes():
    rt = Runtime.create()
    e = rt.new_call(None)
    r = e.handle("What is the FD rate for senior citizens?", lang_hint="ta")
    assert r.lang == "en"


def test_malayalam_and_odia_are_voiced_on_bulbul_v3_with_the_same_voice_family():
    from haanji.voice.sarvam import SarvamVoice
    sent = []

    def handler(req):
        sent.append(json.loads(req.content))
        return httpx.Response(200, json={"audios": ["AAAA"]})
    v = SarvamVoice(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler), base_url="https://x"))
    for lang in ("ml", "or", "pa", "ta", "hi"):
        v.synthesize("x", lang)
    by = {b["language_code"]: b for b in sent}
    for code in ("ml-IN", "od-IN", "pa-IN", "ta-IN"):
        assert by[code]["model"] == "bulbul:v3" and by[code]["speaker"] == "ishita" and "dict_id" not in by[code]
    assert by["hi-IN"]["model"] == "bulbul:v4-flash"
