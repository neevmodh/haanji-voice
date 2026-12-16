"""A call survives a hop to a fresh server instance via the encrypted state snapshot."""
import importlib

import pytest
from fastapi.testclient import TestClient


def _fresh_api(monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "test-key")
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    from haanji import api
    return importlib.reload(api)


def test_call_continues_on_another_instance(monkeypatch):
    api = _fresh_api(monkeypatch)
    c = TestClient(api.app)
    r = c.post("/api/calls", json={"customer_index": 0}).json()
    cid, state = r["call_id"], r["state"]
    api.calls.clear()                                  # simulate a cold instance
    r = c.post(f"/api/calls/{cid}/say", json={"text": "mera debit card kho gaya block karo"},
               headers={"X-HaanJi-State": state}).json()
    assert r["move"] in ("VERIFY", "CLARIFY", "CONFIRM")
    api.calls.clear()
    r2 = c.post(f"/api/calls/{cid}/say", json={"text": "hello"}, headers={"X-HaanJi-State": r["state"]})
    assert r2.status_code == 200


def test_state_is_encrypted_and_tamper_proof(monkeypatch):
    api = _fresh_api(monkeypatch)
    c = TestClient(api.app)
    r = c.post("/api/calls", json={"customer_index": 0}).json()
    cid, state = r["call_id"], r["state"]
    cust = list(api.rt.bank._customers.values())[0]
    import base64, zlib
    nonce, sealed = state.split(".")
    raw = base64.urlsafe_b64decode(sealed + "=" * (-len(sealed) % 4))
    assert cust["mobile"].encode() not in raw and cust["name"].encode() not in raw
    with pytest.raises(zlib.error):
        zlib.decompress(raw)                            # not readable without the key
    api.calls.clear()
    bad = state[:-4] + ("AAAA" if not state.endswith("AAAA") else "BBBB")
    assert c.post(f"/api/calls/{cid}/say", json={"text": "hi"}, headers={"X-HaanJi-State": bad}).status_code == 409
    # a valid state can't be replayed onto a different call id
    other = c.post("/api/calls", json={"customer_index": 1}).json()["call_id"]
    api.calls.clear()
    assert c.post(f"/api/calls/{other}/say", json={"text": "hi"}, headers={"X-HaanJi-State": state}).status_code == 409


def test_unknown_call_without_state_is_404(monkeypatch):
    api = _fresh_api(monkeypatch)
    assert TestClient(api.app).post("/api/calls/nope/say", json={"text": "hi"}).status_code == 404


def test_newer_state_wins_over_a_stale_copy_in_memory(monkeypatch):
    """On serverless hosting a request can land on an instance that still holds an older copy of
    the call. The state the browser sends back is the latest one, so it must win over that copy."""
    api = _fresh_api(monkeypatch)
    c = TestClient(api.app)
    r = c.post("/api/calls", json={"customer_index": 0}).json()
    cid, greet_state = r["call_id"], r["state"]
    r = c.post(f"/api/calls/{cid}/say", json={"text": "mera debit card kho gaya block karo"},
               headers={"X-HaanJi-State": greet_state}).json()
    assert r["move"] == "VERIFY" and r["awaiting"] == "auth"
    stale, _ = api.load_state(api.rt, greet_state, cid)
    api.calls[cid] = stale                             # this instance only saw the greeting
    r2 = c.post(f"/api/calls/{cid}/say", json={"text": "0000"},
                headers={"X-HaanJi-State": r["state"]}).json()
    assert r2["move"] == "VERIFY" and r2["awaiting"] == "auth"   # a wrong-digits answer, not "didn't understand"


def test_memory_copy_kept_when_it_is_newer_than_the_state_sent(monkeypatch):
    api = _fresh_api(monkeypatch)
    c = TestClient(api.app)
    r = c.post("/api/calls", json={"customer_index": 0}).json()
    cid, greet_state = r["call_id"], r["state"]
    c.post(f"/api/calls/{cid}/say", json={"text": "mera debit card kho gaya block karo"},
           headers={"X-HaanJi-State": greet_state})
    newer = api.calls[cid]
    assert api._call(cid, greet_state) is newer        # an older snapshot never rolls the call back
