import os

os.environ["HAANJI_LEDGER"] = ":memory:"

from fastapi.testclient import TestClient  # noqa: E402

from haanji import api  # noqa: E402

client = TestClient(api.app)


def test_full_call_over_http():
    cust = client.get("/api/demo/customers").json()[0]
    r = client.post("/api/calls", json={"customer_index": cust["index"]}).json()
    cid = r["call_id"]
    assert r["move"] == "GREET" and r["source"] == "SIMULATED_CBS"
    r = client.post(f"/api/calls/{cid}/say", json={"text": "mera debit card block karo permanent"}).json()
    assert r["move"] == "VERIFY"
    r = client.post(f"/api/calls/{cid}/say", json={"text": cust["debit_card_last4_hint"]}).json()
    assert r["awaiting"] == "otp"
    code = client.get(f"/api/calls/{cid}/sms").json()["messages"][0].split(":")[1].split()[0]
    r = client.post(f"/api/calls/{cid}/keypad", json={"digits": code}).json()
    assert r["move"] == "CONFIRM" and r["tier"] == 2
    r = client.post(f"/api/calls/{cid}/say", json={"text": "haan"}).json()
    assert r["move"] == "ACT"
    led = client.get(f"/api/calls/{cid}/ledger", headers={"X-HaanJi-State": r["state"]}).json()
    assert led["chain_ok"] and code not in str(led["events"])


def test_keypad_rejects_non_digits_and_unknown_call():
    r = client.post("/api/calls", json={"customer_index": 0}).json()
    assert client.post(f"/api/calls/{r['call_id']}/keypad", json={"digits": "12ab"}).status_code == 422
    assert client.post("/api/calls/NOPE/say", json={"text": "hi"}).status_code == 404


def test_frontend_served():
    assert "HaanJi" in client.get("/").text


def test_voice_turn_with_mocked_sarvam(monkeypatch):
    import base64

    import httpx

    from haanji.voice.sarvam import SarvamVoice

    def handler(req):
        if req.url.path == "/speech-to-text":
            return httpx.Response(200, json={"transcript": "senior citizen FD rate kya hai", "language_code": "hi-IN"})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"ID3").decode()]})

    mocked = SarvamVoice(api_key="k", client=httpx.Client(base_url="https://api.sarvam.ai",
                                                           transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(api, "turn_voice", mocked)
    cid = client.post("/api/calls", json={"customer_index": 0}).json()["call_id"]
    r = client.post(f"/api/calls/{cid}/speak", files={"audio": ("turn.wav", b"RIFF0000WAVE", "audio/wav")}).json()
    assert r["heard"].startswith("senior") and r["move"] == "ANSWER" and r["audio_b64"]
    assert set(r["timings_ms"]) == {"stt", "engine", "tts"}
    led = client.get(f"/api/calls/{cid}/ledger", headers={"X-HaanJi-State": r["state"]}).json()
    assert any(e["event"] == "latency" for e in led["events"])


def test_voice_turn_without_key_is_503(monkeypatch):
    from haanji.voice.sarvam import SarvamVoice
    monkeypatch.setattr(api, "voice", SarvamVoice(api_key=""))
    cid = client.post("/api/calls", json={"customer_index": 0}).json()["call_id"]
    assert client.post(f"/api/calls/{cid}/speak", files={"audio": ("t.wav", b"x", "audio/wav")}).status_code == 503


def test_regional_language_turn_is_reheard_in_translate_mode(monkeypatch):
    import base64

    import httpx

    from haanji.voice.sarvam import SarvamVoice
    modes = []

    def handler(req):
        if req.url.path == "/speech-to-text":
            body = req.content.decode("utf-8", "ignore")
            mode = "translate" if 'name="mode"\r\n\r\ntranslate' in body else "default"
            modes.append(mode)
            if mode == "translate":
                return httpx.Response(200, json={"transcript": "What is the FD rate for senior citizens for one year",
                                                 "language_code": "ta-IN"})
            return httpx.Response(200, json={"transcript": "மூத்த குடிமக்களுக்கு FD வட்டி என்ன", "language_code": "ta-IN"})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"ID3").decode()]})

    monkeypatch.setattr(api, "turn_voice", SarvamVoice(api_key="k", client=httpx.Client(
        base_url="https://api.sarvam.ai", transport=httpx.MockTransport(handler))))
    cid = client.post("/api/calls", json={"customer_index": 0}).json()["call_id"]
    r = client.post(f"/api/calls/{cid}/speak", files={"audio": ("t.wav", b"RIFF", "audio/wav")}).json()
    assert modes == ["default", "translate"] and "Tamil" in r["text"] and r["move"] == "ANSWER"
    client.post(f"/api/calls/{cid}/speak", files={"audio": ("t.wav", b"RIFF", "audio/wav")})
    assert modes[-1] == "translate" and len(modes) == 3   # later turns go straight to translate mode


def test_filler_and_voice_metrics():
    start = client.post("/api/calls", json={"customer_index": 0}).json()
    cid = start["call_id"]
    f = client.get(f"/api/calls/{cid}/filler").json()
    assert f["text"] and f["lang"]
    assert client.post(f"/api/calls/{cid}/metrics", json={"name": "barge_in_stop_ms", "value": 263.4}).status_code == 200
    assert client.post(f"/api/calls/{cid}/metrics", json={"name": "anything", "value": 1}).status_code == 422
    ev = client.get(f"/api/calls/{cid}/ledger", headers={"X-HaanJi-State": start["state"]}).json()["events"]
    assert any(e["event"] == "voice_metric" for e in ev)
