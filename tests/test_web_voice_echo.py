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
