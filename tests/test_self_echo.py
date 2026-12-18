from haanji.voice.echo import is_self_echo

REPLY = "ज़रूर। आपके खाते की सुरक्षा के लिए, अपने डेबिट कार्ड या सेविंग्स खाते के आख़िरी चार अंक बताइए।"


def test_haanjis_own_words_heard_back_are_echo():
    assert is_self_echo("आपके खाते की सुरक्षा के लिए अपने डेबिट कार्ड", REPLY)


def test_the_callers_own_words_are_not_echo():
    assert not is_self_echo("तीन दो पांच सात", REPLY)                 # short: never treated as echo
    assert not is_self_echo("मेरा अकाउंट बैलेंस बताइए जल्दी से", REPLY)
    assert not is_self_echo("anything at all here", None)


def test_speak_drops_an_echo_turn(monkeypatch):
    import base64
    import httpx
    from fastapi.testclient import TestClient
    from haanji import api
    from haanji.voice.sarvam import SarvamVoice
    client = TestClient(api.app)
    cid_r = client.post("/api/calls", json={"customer_index": 0, "lang": "hi"}).json()
    greet = cid_r["text"]

    def handler(req):
        if req.url.path == "/speech-to-text":
            return httpx.Response(200, json={"transcript": greet[:60], "language_code": "hi-IN"})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"ID3").decode()]})
    monkeypatch.setattr(api, "turn_voice", SarvamVoice(api_key="k", client=httpx.Client(
        base_url="https://api.sarvam.ai", transport=httpx.MockTransport(handler))))
    r = client.post(f"/api/calls/{cid_r['call_id']}/speak", headers={"X-HaanJi-State": cid_r["state"]},
                    files={"audio": ("t.wav", b"RIFF", "audio/wav")}, data={"overlap": "1"}).json()
    assert r.get("empty") and r.get("echo")
    # the same words said after HaanJi stopped are the caller's own: answered, not dropped
    r = client.post(f"/api/calls/{cid_r['call_id']}/speak", headers={"X-HaanJi-State": cid_r["state"]},
                    files={"audio": ("t.wav", b"RIFF", "audio/wav")}).json()
    assert not r.get("empty") and r["heard"]


def test_spoken_digits_are_compared_too():
    from haanji.api import rt
    e = rt.new_call(None)
    e.greet()
    e.last_spoken = "आख़िरी अंक शून्य शून्य शून्य एक या शून्य शून्य शून्य दो डिजिटल"
    assert is_self_echo("शून्य शून्य दो डिजिटल", e.last_spoken)
