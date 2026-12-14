"""#56: the bank's own words are said the way a person would say them."""
import json
import re
from pathlib import Path

import httpx
import pytest

from haanji.voice.normalize import speakable
from haanji.voice.sarvam import SarvamError, SarvamVoice

ROOT = Path(__file__).resolve().parents[1]
DICT = ROOT / "data/lang/pronunciations.json"


def doc():
    return json.loads(DICT.read_text(encoding="utf-8"))["pronunciations"]


# ---------------------------------------------------------------- the dictionary file
def test_the_file_is_in_sarvams_format_for_the_four_voiced_languages():
    d = doc()
    assert set(d) == {"hi-IN", "en-IN", "mr-IN", "gu-IN"}
    assert all(isinstance(w, str) and isinstance(s, str) and s.strip() for block in d.values() for w, s in block.items())


def test_it_covers_at_least_25_words_and_stays_inside_sarvams_limit_of_100():
    d = doc()
    assert len({w for block in d.values() for w in block}) >= 25
    assert sum(len(b) for b in d.values()) <= 100             # 100 words per dictionary


def test_every_language_covers_the_bank_name_and_the_words_callers_hear_most():
    for lang, block in doc().items():
        for w in ("AU Bank", "HaanJi", "EMI", "FD", "UPI", "KYC", "NEFT", "IMPS", "RuPay", "OTP", "ATM"):
            assert w in block, f"{lang} lacks {w}"


def test_regional_blocks_are_written_in_their_own_script():
    d = doc()
    assert re.search(r"[ऀ-ॿ]", d["hi-IN"]["EMI"]) and re.search(r"[ऀ-ॿ]", d["mr-IN"]["EMI"])
    assert re.search(r"[઀-૿]", d["gu-IN"]["EMI"])
    assert d["en-IN"]["AU Bank"] == "A U Bank"


def test_every_acronym_in_what_haanji_says_in_english_has_an_entry():
    """If a template or an approved card says 'IFSC' and the dictionary doesn't know it, TTS will say 'iffsk'."""
    from haanji.dialogue import templates
    from haanji.kb.store import KnowledgeBase, SAMPLE_KB
    texts = [v["en"] for v in templates.T.values()]
    for c in KnowledgeBase(SAMPLE_KB).cards:
        texts += [v for v in (c.get("say") or {}).values() if isinstance(v, str)]
    found = {m for t in texts for m in re.findall(r"\b[A-Z]{2,}\b", re.sub(r"\{[^}]*\}", "", t))}
    known = set(doc()["en-IN"]) | {w for k in doc()["en-IN"] for w in k.split()}
    missing = sorted(found - known - {"I", "AM", "PM"})
    assert not missing, f"acronyms spoken but not in pronunciations.json: {missing}"


# ---------------------------------------------------------------- dict_id on every text-to-speech request
def voice(seen, **kw):
    def handler(request):
        seen.append(request)
        if request.url.path == "/text-to-speech/pronunciation-dictionary":
            return httpx.Response(200, json={"dictionary_id": "p_abc123"})
        return httpx.Response(200, json={"audios": ["QUJD"]})
    return SarvamVoice(api_key="k", client=httpx.Client(base_url="https://api.sarvam.ai",
                                                        transport=httpx.MockTransport(handler)), **kw)


def tts_body(req):
    return json.loads(req.content)


def test_dict_id_is_sent_when_configured_and_the_text_is_left_to_the_dictionary(monkeypatch):
    monkeypatch.setenv("SARVAM_TTS_DICT_ID", "p_abc123")
    seen = []
    voice(seen).synthesize("Your EMI is due at AU Bank", "en")
    b = tts_body(seen[0])
    assert b["dict_id"] == "p_abc123" and b["text"] == "Your EMI is due at AU Bank"


def test_dict_id_is_left_out_when_not_configured_and_the_text_is_spelled_out(monkeypatch):
    monkeypatch.delenv("SARVAM_TTS_DICT_ID", raising=False)
    seen = []
    voice(seen).synthesize("Your EMI is due at AU Bank", "en")
    b = tts_body(seen[0])
    assert "dict_id" not in b and b["text"] == "Your E M I is due at A U Bank"


def test_dict_id_is_left_out_for_a_model_that_does_not_support_dictionaries(monkeypatch):
    monkeypatch.setenv("SARVAM_TTS_DICT_ID", "p_abc123")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v2")
    seen = []
    voice(seen).synthesize("Your EMI is due", "en")
    assert "dict_id" not in tts_body(seen[0]) and "E M I" in tts_body(seen[0])["text"]


def test_the_server_runs_without_a_dictionary(monkeypatch):
    monkeypatch.delenv("SARVAM_TTS_DICT_ID", raising=False)
    seen = []
    assert voice(seen).synthesize("Namaste", "hinglish").audio_b64 == "QUJD"


# ---------------------------------------------------------------- creating the dictionary
def test_creating_the_dictionary_uploads_the_file_and_returns_its_id():
    seen = []
    assert voice(seen).create_pronunciation_dictionary(DICT) == "p_abc123"
    req = seen[0]
    assert req.method == "POST" and req.url.path == "/text-to-speech/pronunciation-dictionary"
    assert req.headers["api-subscription-key"] == "k" and req.headers["content-type"].startswith("multipart/form-data")
    assert b'name="file"' in req.content and b"pronunciations" in req.content and b"A U Bank" in req.content


def test_a_refused_upload_is_an_error_with_the_reason():
    v = SarvamVoice(api_key="k", client=httpx.Client(base_url="https://api.sarvam.ai", transport=httpx.MockTransport(
        lambda r: httpx.Response(400, text="too many words"))))
    with pytest.raises(SarvamError, match="400.*too many words"):
        v.create_pronunciation_dictionary(DICT)


def test_the_cli_prints_the_id_and_tells_you_which_variable_to_set(monkeypatch, capsys):
    from haanji import cli
    monkeypatch.setattr(SarvamVoice, "create_pronunciation_dictionary", lambda self, path: "p_xyz")
    monkeypatch.setenv("SARVAM_API_KEY", "secret-key-123")
    cli.main(["voice-dict"])
    out = capsys.readouterr().out
    assert "SARVAM_TTS_DICT_ID=p_xyz" in out and "secret-key-123" not in out


def test_the_cli_refuses_clearly_without_a_key(monkeypatch):
    from haanji import cli
    monkeypatch.setenv("HAANJI_NO_DOTENV", "1")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="SARVAM_API_KEY"):
        cli.main(["voice-dict"])


# ---------------------------------------------------------------- the text pre-pass
@pytest.mark.parametrize("said,spoken", [
    ("Welcome to AU Bank.", "Welcome to A U Bank."),
    ("Your EMI of ₹21,819 is due.", "Your E M I of ₹21,819 is due."),
    ("UPI and NEFT and IMPS", "U P I and N E F T and I M P S"),
    ("AU बैंक में स्वागत है, आपकी EMI", "A U बैंक में स्वागत है, आपकी E M I"),
])
def test_acronyms_are_spelled_out(said, spoken):
    assert speakable(said) == spoken


@pytest.mark.parametrize("text", ["Your FDs are safe", "PAYMENTS due", "a plain sentence", "Reference RB1234", ""])
def test_other_words_and_numbers_are_left_alone(text):
    assert speakable(text) == text


def test_the_pre_pass_does_not_change_what_is_shown_only_what_is_sent_to_speech(monkeypatch):
    monkeypatch.delenv("SARVAM_TTS_DICT_ID", raising=False)
    from haanji.runtime import Runtime
    r = Runtime.create().new_call(None).greet()
    assert "AU Bank" in r.text and "A U Bank" not in r.text
