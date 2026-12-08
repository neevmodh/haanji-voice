"""Task 5: the call record is encrypted at rest and only the call's holder can read it."""
import sqlite3

from fastapi.testclient import TestClient

from haanji.ledger import CallLedger

KEY = bytes(range(32))


def test_payloads_are_ciphertext_on_disk(tmp_path):
    db = tmp_path / "l.sqlite"
    led = CallLedger(db, key=KEY)
    led.append("turn", {"call_id": "C1", "text": "block card ending 4521", "intent": "block_card"})
    raw = sqlite3.connect(db).execute("SELECT payload FROM events").fetchone()[0]
    assert raw.startswith("enc:v1:") and "block_card" not in raw and "4521" not in raw
    assert led.events("C1")[0]["payload"]["intent"] == "block_card"
    assert led.verify() == (True, None)


def test_chain_verifies_without_the_key_and_wrong_key_reads_nothing(tmp_path):
    db = tmp_path / "l.sqlite"
    CallLedger(db, key=KEY).append("turn", {"call_id": "C1", "intent": "balance"})
    assert CallLedger(db, key=bytes(32)).verify() == (True, None)
    assert CallLedger(db, key=bytes(32)).events("C1")[0]["payload"].get("encrypted") is True


def test_moving_a_ciphertext_to_another_row_is_detected(tmp_path):
    db = tmp_path / "l.sqlite"
    led = CallLedger(db, key=KEY)
    led.append("turn", {"call_id": "A", "intent": "balance"})
    led.append("turn", {"call_id": "B", "intent": "block_card"})
    c = sqlite3.connect(db)
    a = c.execute("SELECT payload FROM events WHERE call_id='A'").fetchone()[0]
    c.execute("UPDATE events SET payload=? WHERE call_id='B'", (a,))
    c.commit()
    assert led.verify()[0] is False


def test_a_call_id_alone_cannot_read_a_record():
    from haanji import api
    client = TestClient(api.app)
    a = client.post("/api/calls", json={"customer_index": 0}).json()
    b = client.post("/api/calls", json={"customer_index": 1}).json()
    assert client.get(f"/api/calls/{a['call_id']}/ledger").status_code == 401
    # another call's state does not open this call's record
    assert client.get(f"/api/calls/{a['call_id']}/ledger", headers={"X-HaanJi-State": b["state"]}).status_code == 403
    assert client.get(f"/api/calls/{a['call_id']}/ledger", headers={"X-HaanJi-State": a["state"]}).status_code == 200


def test_analytics_can_be_restricted_to_staff(monkeypatch):
    from haanji import api
    client = TestClient(api.app)
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "staff-only")
    assert client.get("/api/analytics").status_code == 401
    assert client.get("/api/analytics", headers={"X-Admin-Token": "staff-only"}).status_code == 200
