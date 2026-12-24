"""The audit copy kept outside HaanJi: encrypted rows, a chain anyone can recompute, and a signature HaanJi can't make."""
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from haanji.cli import main
from haanji.ledger import CallLedger, export


@pytest.fixture
def ledger():
    led = CallLedger(":memory:", key=b"k" * 32)
    led.append("turn", {"call_id": "CALL-1", "role": "caller", "text": "mera balance batao", "intent": "balance"})
    led.append("gate_decision", {"call_id": "CALL-1", "kind": "DENIED", "reason": "verification failed"})
    led.append("latency", {"call_id": "CALL-1", "engine": 6.0, "first_audio_ms": 620})
    led.append("handoff", {"call_id": "CALL-1", "department": "CARDS", "reason": "x"})
    return led


def test_the_copy_holds_no_words_and_its_chain_checks(ledger):
    lines = export.to_lines(export.rows(ledger))
    assert "balance" not in lines and "DENIED" not in lines
    ok, bad, last = export.check(lines)
    assert ok and bad is None and last == export.rows(ledger)[-1]["hash"]


def test_two_files_join_up_and_a_missing_one_shows(ledger):
    a, b = export.to_lines(export.rows(ledger)[:2]), export.to_lines(export.rows(ledger, after=2))
    _, _, last = export.check(a)
    assert export.check(b, last)[0]
    assert not export.check(export.to_lines(export.rows(ledger, after=3)), last)[0]


@pytest.mark.parametrize("field, value", [("ts", "2020-01-01"), ("event", "other"), ("payload", "enc:v1:x"), ("call_id", "CALL-2")])
def test_any_change_breaks_the_chain(ledger, field, value):
    rows = export.rows(ledger)
    rows[1][field] = value
    assert export.check(export.to_lines(rows))[:2] == (False, rows[1]["seq"])


def test_a_rewritten_chain_still_fails_the_signature(ledger, tmp_path, capsys):
    """Somebody with the database could recompute every hash. They cannot make the signature again."""
    key = ec.generate_private_key(ec.SECP256R1())
    pub = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    data = export.to_lines(export.rows(ledger)).encode()
    sig = key.sign(data, ec.ECDSA(hashes.SHA256()))
    forged = CallLedger(":memory:", key=b"k" * 32)
    forged.append("turn", {"call_id": "CALL-1", "role": "caller", "text": "nothing happened"})
    fake = export.to_lines(export.rows(forged)).encode()
    assert export.check(fake.decode())[0] and not export.signed(fake, sig, pub)
    for name, content in (("a", data), ("f", fake), ("s", sig), ("p", pub)):
        (tmp_path / name).write_bytes(content)
    main(["audit-check", str(tmp_path / "a"), "--sig", str(tmp_path / "s"), "--pubkey", str(tmp_path / "p")])
    assert "signature: ok" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["audit-check", str(tmp_path / "f"), "--sig", str(tmp_path / "s"), "--pubkey", str(tmp_path / "p")])


def test_records_that_are_not_encrypted_are_never_exported():
    led = CallLedger(":memory:", key=None)
    led._key = None
    led.append("turn", {"call_id": "CALL-1", "text": "hello"})
    with pytest.raises(export.NotEncrypted):
        export.rows(led)


def test_monitoring_gets_numbers_only(ledger):
    n = export.numbers(ledger)
    assert n == {"Up": 1, "Calls": 1, "Turns": 1, "Refusals": 1, "Transfers": 1, "SecurityEvents": 0, "AiCalls": 0, "SpeechErrors": 0,
                 "FirstAudioP95Ms": 620.0, "EngineP95Ms": 6.0}
    assert all(isinstance(v, (int, float)) for v in n.values()) and "CALL" not in json.dumps(n)


def test_a_small_load_test_against_a_real_server(tmp_path):
    import socket
    import threading
    import time

    import uvicorn

    from haanji import api, loadtest
    from haanji.runtime import Runtime
    old, api.rt = api.rt, Runtime.create()
    old_limit, api.CALLS_PER_MINUTE = api.CALLS_PER_MINUTE, 1000
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        r = loadtest.run(f"http://127.0.0.1:{port}", calls=8)
        assert r["finished"] == 8 and not r["errors"] and r["requests"] == 8 * (1 + len(loadtest.TURNS))
    finally:
        server.should_exit = True
        thread.join(5)
        api.rt, api.CALLS_PER_MINUTE = old, old_limit
