"""Offline checks for the synthetic listening sheet."""
import json
import runpy
import sys
from pathlib import Path

import httpx
import pytest

from haanji.voice.sarvam import SPEAKERS, SarvamVoice

script = runpy.run_path(str(Path(__file__).parents[1] / "scripts/voice_audition.py"))


def test_preview_is_offline_and_covers_each_configured_language(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["voice_audition.py", "--preview"])
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("discovery in preview"))
    monkeypatch.setattr(SarvamVoice, "synthesize", lambda *a, **k: pytest.fail("live synthesis in preview"))
    script["main"]()
    page = Path("voice-audition.html").read_text()
    assert set(script["LINES"]) == set(SPEAKERS)
    assert len(set(script["LINES"].values())) == len(SPEAKERS)
    for lang in SPEAKERS:
        assert f"<h2>{lang}</h2>" in page
    for term in ("AU Small Finance Bank", "UPI", "EMI", "FD", "RuPay Classic", "RuPay Platinum", "Royale", "Vikaas"):
        assert page.count(term) == len(SPEAKERS)
    assert "<audio" not in page


def test_candidate_requests_match_call_settings_and_report_partial_failures(monkeypatch):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if len(seen) == 2:
            return httpx.Response(503, text="private provider error")
        return httpx.Response(200, json={"audios": ["QQ=="]})

    monkeypatch.setenv("SARVAM_TTS_DICT_ID", "private-dict")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "custom_enhi_customer")
    with httpx.Client(base_url="https://test", transport=httpx.MockTransport(handler)) as client:
        voice = SarvamVoice(api_key="private-key", client=client)
        names = ["other_hi_customer", "custom_enhi_customer", "next_enhi_customer", "last_enhi_customer"]
        page, count, failed = script["generate"](voice, ["hinglish"], names, 2)
        assert voice.speaker_for("hinglish") == "custom_enhi_customer"
    assert (count, failed) == (8, 1)
    assert [r["speaker"] for r in seen] == ["custom_enhi_customer"] * 4 + ["next_enhi_customer"] * 4
    assert all(r["language_code"] == "hi-IN" and r["dict_id"] == "private-dict" for r in seen)
    assert [r["text"] for r in seen[:4]] == [r["text"] for r in seen[4:]]
    assert page.count("<audio") == 7 and "Clip failed" in page and "private" not in page
