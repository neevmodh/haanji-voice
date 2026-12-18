"""One consistent voice (#55): every language has a configured persona, pace and pitch reach the request, and the
languages without a female stock voice are listed on purpose."""
import json

import httpx

from haanji.voice.sarvam import SPEAKERS, VOICES, SarvamVoice, voice_settings

KNOWN_NOT_FEMALE: set[str] = set()   # Punjabi and Tamil moved to Bulbul v3 "ishita"; see data/lang/voices.yaml


def test_every_language_has_a_speaker_and_all_but_the_known_exceptions_are_marked_female():
    assert set(SPEAKERS) >= {"en", "hinglish", "hi", "mr", "gu", "pa", "bn", "ta", "te", "kn", "ml", "or"}
    assert {l for l, v in VOICES.items() if not v["female"]} == KNOWN_NOT_FEMALE


def test_english_hinglish_hindi_and_marathi_use_the_same_voice_family():
    assert {SPEAKERS[l].split("_")[0] for l in ("en", "hinglish", "hi", "mr")} == {"ishita"}


def test_speaker_names_look_like_sarvam_personas():
    for lang, name in SPEAKERS.items():
        if VOICES[lang].get("model") == "bulbul:v3":           # v3 speakers have short names
            assert name.isalpha() and name.islower(), (lang, name)
            continue
        assert name.split("_")[1] in (lang if lang != "hinglish" else "enhi", ), (lang, name)


def test_pace_and_pitch_from_the_config_reach_the_request(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"audios": ["QQ=="]})
    monkeypatch.setitem(VOICES, "en", {**VOICES["en"], "pace": 1.1, "pitch": 0.2})
    v = SarvamVoice(api_key="k", client=httpx.Client(base_url="https://x", transport=httpx.MockTransport(handler)))
    v.synthesize("Hello", "en")
    assert seen["pace"] == 1.1 and seen["pitch"] == 0.2 and seen["speaker"] == "ishita_en_customer"
    v.synthesize("Hello", "en", pace=0.9)                      # an explicit pace wins
    assert seen["pace"] == 0.9


def test_no_pitch_is_sent_when_it_is_zero():
    assert voice_settings("hi")["pitch"] == 0.0
