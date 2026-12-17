"""The shared PostgreSQL ledger. Runs only when HAANJI_TEST_DATABASE_URL points at a database the test may write
to; each test uses its own throwaway table and drops it afterwards."""
import os
import threading
import uuid

import pytest

from haanji.ledger.store import CallLedger, is_database_url

URL = os.environ.get("HAANJI_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not is_database_url(URL), reason="set HAANJI_TEST_DATABASE_URL to run")
KEY = b"k" * 32


@pytest.fixture
def table():
    name = f"test_{uuid.uuid4().hex[:12]}"
    yield name
    CallLedger(URL, key=KEY, table=name)._pg.drop()


def test_two_instances_write_one_chain(table):
    a, b = CallLedger(URL, key=KEY, table=table), CallLedger(URL, key=KEY, table=table)
    for i in range(5):
        a.append("turn", {"call_id": "CALL-a", "text": f"a{i}"})
        b.append("turn", {"call_id": "CALL-b", "text": f"b{i}"})
    assert a.backend == "postgres"
    assert a.verify() == (True, None) and b.verify() == (True, None)
    assert a.call_ids() == ["CALL-a", "CALL-b"]
    assert [e["payload"]["text"] for e in b.events("CALL-a")] == [f"a{i}" for i in range(5)]


def test_concurrent_appends_never_fork_the_chain(table):
    ledgers = [CallLedger(URL, key=KEY, table=table) for _ in range(4)]

    def work(led, n):
        for i in range(10):
            led.append("turn", {"call_id": f"CALL-{n}", "text": str(i)})
    threads = [threading.Thread(target=work, args=(led, n)) for n, led in enumerate(ledgers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert ledgers[0].verify() == (True, None) and len(ledgers[0].events()) == 40


def test_an_edited_row_breaks_the_chain(table):
    led = CallLedger(URL, key=KEY, table=table)
    for i in range(3):
        led.append("turn", {"call_id": "CALL-x", "text": str(i)})
    led._pg.rows("UPDATE events SET payload = 'edited' WHERE seq = (SELECT min(seq) + 1 FROM events) RETURNING seq")
    ok, bad = led.verify()
    assert not ok and bad is not None


def test_payloads_are_encrypted_at_rest(table):
    led = CallLedger(URL, key=KEY, table=table)
    led.append("turn", {"call_id": "CALL-x", "text": "mera balance batao"})
    stored = led._pg.rows("SELECT payload FROM events")[0][0]
    assert stored.startswith("enc:v1:") and "balance" not in stored
    assert led.events()[0]["payload"]["text"] == "mera balance batao"


def test_a_batch_is_written_once_and_read_back_in_order(table):
    led = CallLedger(URL, key=KEY, table=table)
    led.begin_batch()
    for i in range(6):
        led.append("turn", {"call_id": "CALL-b", "text": str(i)})
    other = CallLedger(URL, key=KEY, table=table)
    assert other.events() == []                       # nothing written while the request is in flight
    assert len(led.events()) == 6                     # a read in the same process writes the held rows first
    led.end_batch()
    assert [e["payload"]["text"] for e in other.events()] == [str(i) for i in range(6)]
    assert other.verify() == (True, None)


def test_batches_from_two_instances_chain_together(table):
    a, b = CallLedger(URL, key=KEY, table=table), CallLedger(URL, key=KEY, table=table)
    a.begin_batch(); b.begin_batch()
    for i in range(3):
        a.append("turn", {"call_id": "CALL-a", "text": str(i)})
        b.append("turn", {"call_id": "CALL-b", "text": str(i)})
    b.end_batch(); a.end_batch()
    assert a.verify() == (True, None) and len(a.events()) == 6
