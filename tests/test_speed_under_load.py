"""What made 50 calls at once slow on the live server, on 25 December: new HTTP clients and one disk write per event."""
import sqlite3

from haanji.kb import KnowledgeBase
from haanji.ledger import CallLedger
from haanji.runtime import Runtime
from haanji.state import dump, load


def test_a_restored_call_reuses_the_connections(monkeypatch):
    for k, v in {"HAANJI_NLU": "hybrid", "LLM_BASE_URL": "http://127.0.0.1:9", "LLM_API_KEY": "x", "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    rt = Runtime.create()
    a = rt.new_call(None)
    b, _ = load(rt, dump(rt, a), a.s.call_id)
    client = lambda e: getattr(e._fallback, "steps", None)[-1]._client
    assert client(a) is client(b)


def test_one_commit_per_request_and_other_processes_see_it_afterwards(tmp_path):
    led = CallLedger(tmp_path / "l.sqlite", key=b"k" * 32)
    other = sqlite3.connect(tmp_path / "l.sqlite")
    count = lambda: other.execute("SELECT count(*) FROM events").fetchone()[0]
    led.begin_batch()
    for i in range(5):
        led.append("turn", {"call_id": "CALL-1", "n": i})
    assert count() == 0 and len(led.events("CALL-1")) == 5       # this call's own page sees them at once
    led.end_batch()
    assert count() == 5
    led.append("turn", {"call_id": "CALL-1", "n": 5})             # outside a request (a phone call): written at once
    assert count() == 6 and led.verify() == (True, None)


def test_a_remembered_search_cannot_be_changed_by_its_reader():
    kb = KnowledgeBase()
    first = kb.search("home loan rate")
    first.clear()
    assert kb.search("home loan rate")
