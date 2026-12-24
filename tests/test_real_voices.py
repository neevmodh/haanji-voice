"""The tools for the test with real voices, and the honest speed measurement."""
import asyncio
import http.client
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from haanji import bench_voices, record, speedtest
from haanji.runtime import Runtime
from haanji.voice.stream import StreamSession


@pytest.fixture(autouse=True)
def rules_only(monkeypatch):
    for k, v in {"HAANJI_NLU": "rules", "HAANJI_KB_SELECT": "off", "HAANJI_PHRASING": "template", "HAANJI_TRANSLATE": "0"}.items():
        monkeypatch.setenv(k, v)


def test_twenty_lines_in_each_of_the_five_languages_and_all_are_understood_when_written():
    """First score, before any code was changed for them: 93 of 100."""
    assert {k: len(v) for k, v in bench_voices.lines().items()} == {"en": 20, "hinglish": 20, "hi": 20, "mr": 20, "gu": 20}
    res = bench_voices.score_text()
    assert not [(r["said"], r["got"]) for r in res["rows"] if not r["ok"]] and res["n"] == 100


@pytest.mark.parametrize("said, heard, wrong", [
    ("Mera card block karo", "mera card block karo.", 0), ("four eight two one", "4821", 0),
    ("मेरा कार्ड ब्लॉक करो", "मेरा कार ब्लॉक करो", 1), ("block my card", "", 3), ("block it", "please block it now", 2)])
def test_word_errors(said, heard, wrong):
    assert bench_voices.word_errors(said, heard)[0] == wrong


def test_recordings_are_scored_and_the_report_names_nobody(tmp_path, monkeypatch):
    for name in ("asha/hinglish-2.webm", "asha/en-16.webm", "asha/notes.txt", "asha/en-99.webm"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(b"x")
    heard = {"hinglish-2.webm": ("mera debit card kho gaya block kar do", "hi"), "en-16.webm": ("4 8 2 7", "en")}
    monkeypatch.setattr("haanji.voice.sarvam.hear", lambda v, audio, name, kind, known: (
        SimpleNamespace(transcript=heard[name][0], ms=300), heard[name][1], None))
    res = bench_voices.score_recordings(tmp_path, voice=object())
    assert res["n"] == 2 and res["understood"] == 1                       # a wrong digit is a miss, never "close enough"
    text = bench_voices.report(res)
    assert "asha" not in text and "1 person" in text and "4 8 2 7" in text


def test_only_the_recording_page_itself_can_save(tmp_path):
    record.Handler.folder, old = tmp_path, record.Handler.folder
    server = ThreadingHTTPServer(("127.0.0.1", 0), record.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    def post(path, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("POST", path, b"sound", headers)
        return c.getresponse().status
    try:
        assert post("/save/speaker-1/gu-3", Origin=f"http://127.0.0.1:{port}") == 200
        assert post("/save/speaker-1/gu-4", Origin="https://evil.example") == 400
        assert post("/save/speaker-1/gu-4", Host="evil.example") == 400
        assert post("/save/../../x") == 400
        assert [p.name for p in tmp_path.rglob("*.webm")] == ["gu-3.webm"]
    finally:
        server.shutdown()
        server.server_close()
        record.Handler.folder = old


def test_the_clock_starts_at_the_last_sound():
    loud, quiet = b"\x00\x20" * 100, b"\x01\x00" * 500
    assert speedtest.cut_silence(loud + quiet) == loud


def test_the_log_also_keeps_the_wait_from_the_callers_last_words():
    class Tts:
        def synthesize(self, text, lang, **kw):
            return SimpleNamespace(audio_b64="eA==", codec="mp3")

    async def go():
        rt = Runtime.create()
        out = []

        async def send(m):
            out.append(m)
        s = StreamSession(rt.new_call(None), Tts(), send, rt.ledger)
        await s.on_partial("home loan ka rate")
        await asyncio.sleep(0.2)                                          # the silence that ends a turn
        s.on_final("home loan ka rate kya hai", "hi-IN")
        await s.wait()
        await s.on_typed("gold loan kaise milta hai")                     # typed: nothing was spoken, so there is no such wait
        await s.wait()
        return [e["payload"] for e in rt.ledger.events() if e["event"] == "latency" and "first_audio_ms" in e["payload"]]
    spoken, typed = asyncio.run(go())
    assert spoken["since_last_word_ms"] >= spoken["first_audio_ms"] + 190
    assert "since_last_word_ms" not in typed


@pytest.mark.parametrize("text, own", [
    ("ek saal ki FD pe kitna milega", False), ("एक साल की एफडी पर कितना मिलेगा", False),
    ("mera FD ek saal ka hai, kitna milega", True), ("मेरी FD अगले महीने mature हो रही है। मुझे कुल कितने पैसे मिलेंगे?", True),
    ("FD agle mahine mature hogi, kitna milega", True)])
def test_a_new_deposit_gets_the_rate_and_an_own_deposit_is_looked_up(text, own):
    rt, mobile = bench_voices._runtime()
    e = rt.new_call(mobile)
    e.greet()
    r = e.handle(text)
    assert (r.move == "VERIFY") is own and bool(r.card) is not own
