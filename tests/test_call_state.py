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
