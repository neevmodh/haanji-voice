"""Several servers together (HAANJI_SHARED_URL): one call, one count of wrong codes, and life goes on without Valkey.
With HAANJI_TEST_SHARED_URL the same tests also run against a real Valkey."""
import importlib
import os
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from haanji.shared import Shared, SharedLockouts

URL = os.environ.get("HAANJI_TEST_SHARED_URL", "")


class FakeValkey:
    """The few commands HaanJi uses, in memory. `down` makes every one of them fail."""

    def __init__(self):
        self.kept, self.sets, self.down = {}, {}, False

    def _up(self):
        if self.down:
            raise ConnectionError("down")

    def ping(self):
        self._up()
        return True

    def set(self, name, value, ex=None):
        self._up()
        self.kept[name] = value
        return True

    def get(self, name):
        self._up()
        return self.kept.get(name)

    def delete(self, name):
        self._up()
        self.sets.pop(name, None)

    def zcount(self, name, low, high):
        self._up()
        return sum(v >= low for v in self.sets.get(name, {}).values())

    def eval(self, script, n, name, now, window, limit, member):
        self._up()
        rows = {k: v for k, v in self.sets.get(name, {}).items() if v > now - window}
        if len(rows) < limit:
            rows[member] = now
            self.sets[name] = rows
            return 1
        return 0

    def lock(self, name, **_):
        self._up()

        class Lock:
            def acquire(self, **_):
                return True

            def release(self):
                pass
        return Lock()

    def pipeline(self):
        db = self

        class Pipe:
            def zadd(self, name, rows):
                db.sets.setdefault(name, {}).update(rows)

            def zremrangebyscore(self, *_):
                pass

            expire = zremrangebyscore

            def execute(self):
                db._up()
        self._up()
        return Pipe()


@pytest.fixture(params=["fake", pytest.param("real", marks=pytest.mark.skipif(not URL, reason="set HAANJI_TEST_SHARED_URL to run"))])
def client(request):
    if request.param == "fake":
        return FakeValkey()
    import valkey
    return valkey.Valkey.from_url(URL)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "test-key-" + uuid.uuid4().hex)
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    from haanji import api as module
    yield importlib.reload(module)
    monkeypatch.undo()
    importlib.reload(module)


def _several(api, client):
    api.shared = Shared("", client=client)
    api.rt.lockouts = SharedLockouts(api.shared)
    return TestClient(api.app)


def _new(c, index=0, visitor=None):
    r = c.post("/api/calls", json={"customer_index": index, "lang": "en", "visitor": visitor or uuid.uuid4().hex}).json()
    return r["call_id"]


def _card(api, index=0):
    return list(api.rt.bank._customers.values())[index]["debit_card"]["last4"]


def test_off_by_default(api):
    assert not api.shared.on and api.shared.status == "off"
    assert type(api._lockouts()).__name__ == "Lockouts"
    assert api.call_lock("CALL-X") is api.call_lock("CALL-X")                 # a plain lock, as before
    body = TestClient(api.app).get("/api/health").json()
    assert "shared" not in body and "server" not in body


def test_a_verified_call_goes_on_where_nobody_knows_it(api, client):
    c = _several(api, client)
    cid = _new(c)
    c.post(f"/api/calls/{cid}/say", json={"text": "what is my balance"})
    tier = c.post(f"/api/calls/{cid}/say", json={"text": _card(api)}).json()["tier"]
    assert tier == 1
    api.calls.clear()                                                          # that server is gone; the browser sends nothing
    r = c.post(f"/api/calls/{cid}/say", json={"text": "debit card status"})
    assert r.status_code == 200 and r.json()["tier"] == tier


def test_an_older_copy_of_a_call_is_never_used(api, client):
    c = _several(api, client)
    cid = _new(c)
    old = api.calls[cid]
    c.post(f"/api/calls/{cid}/say", json={"text": "what is my balance"})
    api.calls.clear()
    c.post(f"/api/calls/{cid}/say", json={"text": _card(api)})                 # the other server goes on
    api.calls[cid] = old                                                       # and the call comes back to the first
    old.shared_version = 1
    assert c.post(f"/api/calls/{cid}/say", json={"text": "debit card status"}).json()["tier"] == 1


def test_an_old_copy_is_dropped_without_a_goodbye(api, client):
    c = _several(api, client)
    cid = _new(c)
    e = api.calls[cid]
    e.shared_version = 0
    assert api._taken_over(cid, e)
    c.post(f"/api/calls/{cid}/say", json={"text": "hello"})
    assert not api._taken_over(cid, api.calls[cid])


def test_nothing_readable_is_kept(api):
    client = FakeValkey()
    c = _several(api, client)
    cid = _new(c)
    c.post(f"/api/calls/{cid}/say", json={"text": "my balance please"})
    who = list(api.rt.bank._customers.values())[0]
    kept = repr(client.kept) + repr(client.sets)
    assert client.kept and not any(x in kept for x in (cid, who["name"], who["mobile"], who["cif_id"], "balance"))


def test_wrong_codes_count_on_every_server(client):
    shared, who = Shared("", client=client), "visitor:" + uuid.uuid4().hex
    one, two = SharedLockouts(shared), SharedLockouts(shared)
    for box in (one, two, one):
        box.fail("auth", (who, "ip:x"), "CIF1")
    assert one.count("auth", who, "CIF1") == two.count("auth", who, "CIF1") == 3
    assert SharedLockouts(shared).locked((who,), "CIF1", 3)
    two.clear("auth", (who,), "CIF1")
    assert SharedLockouts(shared).count("auth", who, "CIF1") == 0


def test_requests_are_counted_together(client):
    shared, name = Shared("", client=client), uuid.uuid4().hex
    assert [shared.hit(name, 2) for _ in range(3)] == [True, True, False]


def test_without_valkey_the_server_goes_on_and_says_so(api):
    client = FakeValkey()
    c = _several(api, client)
    cid = _new(c)
    client.down = True
    r = c.post(f"/api/calls/{cid}/say", json={"text": "what is my balance"})
    assert r.status_code == 200
    r = c.post(f"/api/calls/{cid}/say", json={"text": _card(api)}, headers={"X-HaanJi-State": r.json()["state"]})
    assert r.json()["tier"] == 1
    assert c.get("/api/health").json()["shared"] == "down"
    assert api.shared.hit("x", 1) is None                                      # the server's own count is used
    box = SharedLockouts(api.shared)
    box.fail("auth", ("visitor:a",), "CIF1")
    assert box.count("auth", "visitor:a", "CIF1") == 1
    client.down, api.shared._down_until = False, 0.0
    assert api.shared.status == "ok"


def test_a_store_that_never_answered_is_not_called_ok():
    assert Shared("valkey://127.0.0.1:1/0").status == "down" if importlib.util.find_spec("valkey") else True


def test_no_card_is_changed_when_the_record_cannot_be_written(api):
    rt = api.rt
    who = list(rt.bank._customers.values())[0]
    e = rt.new_call(who["mobile"])
    e.greet("en")
    e.handle("please block my debit card")
    e.handle(who["debit_card"]["last4"])
    e.keypad(rt.sms_outbox[e.s.call_id])
    r = e.handle("temporary block")
    assert e.awaiting == "confirm", r.text

    class Down:
        def __call__(self, event, payload):
            rt.ledger(event, payload)

        def ready(self):
            return False
    e.gate._audit = Down()
    r = e.handle("yes")
    assert "BLK-" not in r.text and e.gate._bank.debit_card(who["cif_id"])["status"].lower() == "active"


def test_the_file_is_always_ready():
    from haanji.ledger import CallLedger
    assert CallLedger(":memory:").ready()


def test_entries_expire(monkeypatch):
    client, now = FakeValkey(), [time.time()]
    box = SharedLockouts(Shared("", client=client, clock=lambda: now[0]), clock=lambda: now[0])
    box.fail("auth", ("visitor:a",), "CIF1")
    now[0] += 901
    assert box.count("auth", "visitor:a", "CIF1") == 0
