from haanji.bank_sim import SimulatedCoreBanking
from haanji.bank_sim.synthetic import generate
from haanji.gate import PolicyGate
from haanji.ledger import CallLedger


def test_chain_verifies_and_detects_tampering():
    led = CallLedger()
    for i in range(5):
        led.append("turn", {"call_id": "C1", "text": f"hello {i}"})
    assert led.verify() == (True, None)
    led._db.execute("UPDATE events SET payload = '{\"text\": \"edited\"}' WHERE seq = 3")
    assert led.verify() == (False, 3)


def test_deleting_a_row_is_detected():
    led = CallLedger()
    for i in range(4):
        led.append("turn", {"call_id": "C1", "i": i})
    led._db.execute("DELETE FROM events WHERE seq = 2")
    ok, bad = led.verify()
    assert not ok and bad == 3


def test_secrets_are_redacted_before_storage():
    led = CallLedger()
    led.append("turn", {"call_id": "C1", "text": "my otp is 445566 and account 2123456789014521"})
    stored = repr(led.events())
    assert "445566" not in stored and "2123456789014521" not in stored


def test_works_as_gate_audit_sink():
    led = CallLedger()
    bank = SimulatedCoreBanking(generate())
    gate = PolicyGate(bank, audit=led)
    c = next(iter(bank._customers.values()))
    s = gate.start_session(c["mobile"])
    gate.request(s, "get_balance")
    evs = led.events(s.call_id)
    assert [e["event"] for e in evs] == ["session_started", "gate_decision"]
    assert evs[1]["payload"]["kind"] == "NEED_AUTH"
    assert led.verify()[0]


def test_a_call_id_with_a_long_digit_run_is_not_redacted_in_the_payload():
    """Call ids are 10 random hex characters; one with 8 or more digits in a row looked like a phone number and was masked,
    so the desk could not match a handoff to its call (a rare, random test failure)."""
    from haanji.ledger import CallLedger
    led = CallLedger(":memory:")
    led.append("handoff", {"call_id": "CALL-83809129DE", "department": "CARDS", "note": "call me on 9876543210"})
    p = led.events()[-1]["payload"]
    assert p["call_id"] == "CALL-83809129DE"
    assert "9876543210" not in p["note"]            # real numbers are still masked


def test_batching_is_a_no_op_on_sqlite():
    from haanji.ledger.store import CallLedger
    led = CallLedger(":memory:", key=b"k" * 32)
    led.begin_batch()
    led.append("turn", {"call_id": "CALL-x", "text": "hi"})
    assert len(led.events()) == 1
    led.end_batch()
    assert led.verify() == (True, None)
