"""HaanJi's own voice leaking into the mic must not cut it off or turn into a caller turn."""
import json
import shutil
import subprocess

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_echo_is_not_a_turn_or_an_interruption():
    out = json.loads(subprocess.run(["node", "tests/js/vad_echo.mjs", "frontend/server-voice.js"],
                                    capture_output=True, text=True, check=True).stdout)
    assert out["echoWhilePlaying"] == {"turns": 0, "barge": 0}   # the echo does not interrupt HaanJi
    assert out["echoTail"] == {"turns": 0, "barge": 0}           # nor become a phantom "Yes."
    assert out["callerTurn"]["turns"] == 1                       # a real caller is still heard
    assert out["bargeIn"]["barge"] == 1                          # and can still talk over HaanJi


def test_demo_picker_lists_last_four_of_each_product():
    from fastapi.testclient import TestClient
    from haanji.api import app
    c = TestClient(app).get("/api/demo/customers").json()[0]
    assert c["refs"] and all(r[-4:].isdigit() and "··" in r for r in c["refs"])


@pytest.mark.parametrize("lang,word", [("hi", "नमस्ते"), ("mr", "नमस्कार"), ("gu", "નમસ્તે"), ("hinglish", "Namaste")])
def test_call_greets_in_the_language_picked(lang, word):
    from fastapi.testclient import TestClient
    from haanji.api import app
    r = TestClient(app).post("/api/calls", json={"customer_index": 0, "lang": lang}).json()
    assert word in r["text"] and r["move"] == "GREET"


def test_hang_up_silences_at_once():
    from pathlib import Path
    js = Path("frontend/app.js").read_text()
    finish = js[js.index("function finish()"):js.index("// ---", js.index("function finish()"))]
    assert "speechSynthesis.cancel()" in finish and "ServerVoice.stop()" in finish
    end = js[js.index("async function endCall()"):js.index("function finish()")]
    assert end.index("finish();") < end.index("/hangup")          # stop the sound before telling the server
    assert "if (state.ended && !r.ended) return;" in js            # a late reply after hang-up stays silent


def test_call_page_has_a_testing_only_digits_panel():
    from pathlib import Path
    html = Path("frontend/index.html").read_text()
    assert 'id="testRefs"' in html and "Testing only" in html
    assert '$("testRefs").hidden' in Path("frontend/app.js").read_text()


def test_only_working_languages_can_be_picked():
    import re
    from pathlib import Path
    html = Path("frontend/index.html").read_text()
    sel = html[html.index('id="recLang"'):html.index("</select>", html.index('id="recLang"'))]
    assert re.findall(r'<option value="([a-z]{2})-IN"', sel) == ["en", "hi", "mr", "gu"]
    assert sel.count("coming soon") >= 7 and "<option disabled>" in sel
