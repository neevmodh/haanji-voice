"""On a shared database, a request's record is saved when that request ends, even if others are still running."""
from __future__ import annotations

from haanji.ledger.store import CallLedger


class Database:
    def __init__(self):
        self.saved = []

    def append_many(self, items):
        self.saved += [(call, event) for _, call, event, _ in items]


def test_a_finished_request_is_saved_while_another_is_in_flight():
    ledger = CallLedger(key=b"")
    ledger._pg = db = Database()
    ledger.begin_batch()                                   # a slow request on the same server
    ledger.begin_batch()
    ledger.append("turn", {"call_id": "CALL-1"})
    assert db.saved == []                                  # still one write per request, not one per event
    ledger.append("specialist", {"call_id": "CALL-1"})
    ledger.end_batch()
    assert db.saved == [("CALL-1", "turn"), ("CALL-1", "specialist")]
    ledger.append("turn", {"call_id": "CALL-2"})
    ledger.end_batch()
    assert db.saved[-1] == ("CALL-2", "turn") and len(db.saved) == 3
