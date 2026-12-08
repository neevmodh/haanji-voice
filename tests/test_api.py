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
    led = client.get(f"/api/ledger/{cid}").json()
    assert led["chain_ok"] and code not in str(led["events"])


def test_keypad_rejects_non_digits_and_unknown_call():
    r = client.post("/api/calls", json={"customer_index": 0}).json()
    assert client.post(f"/api/calls/{r['call_id']}/keypad", json={"digits": "12ab"}).status_code == 422
    assert client.post("/api/calls/NOPE/say", json={"text": "hi"}).status_code == 404


def test_frontend_served():
    assert "HaanJi" in client.get("/").text
