"""Lockout across redials, limits on new calls, staff sign-in by cookie, and how little the demo picker shows."""
import time

import pytest
from fastapi.testclient import TestClient

from haanji import api, state
from haanji.gate.lockout import WINDOW_S, Lockouts
from haanji.runtime import Runtime


def _customer(rt):
    return next(c for c in rt.bank._customers.values() if c["debit_card"])


def _dial(rt, callers, wrong=0):
    c = _customer(rt)
    e = rt.new_call(c["mobile"], callers=callers)
    e.greet()
    e.handle("balance batao")
    for _ in range(wrong):
        if not e.ended:
            e.handle("0000")
    return e


# ------------------------------------------------------------------ redialling
def test_redialling_gives_no_new_tries():
    rt = Runtime.create()
    _dial(rt, ("phone:1",), wrong=2)
    e = _dial(rt, ("phone:1",), wrong=1)
    assert e.s.locked and e.ended
    e = _dial(rt, ("phone:1",))
    assert e.s.locked and e.ended and e.history            # a person takes over at once
    assert "TRANSFER" == e.handle("balance batao").move or e.ended


def test_a_locked_caller_still_gets_general_information():
    rt = Runtime.create()
    _dial(rt, ("phone:1",), wrong=3)
    e = rt.new_call(_customer(rt)["mobile"], callers=("phone:1",))
    e.greet()
    r = e.handle("2 saal ki fd ka rate kya hai")
    assert e.s.locked and r.card and not r.end_call


def test_one_caller_cannot_lock_out_another():
    rt = Runtime.create()
    _dial(rt, ("visitor:a", "ip:1"), wrong=3)
    e = _dial(rt, ("visitor:b", "ip:1"))
    assert not e.s.locked and e.awaiting == "auth"
    assert e.handle(_customer(rt)["debit_card"]["last4"]) and e.s.tier >= 1


def test_changing_the_caller_id_meets_the_address_limit():
    rt = Runtime.create()
    for i in range(4):
        _dial(rt, (f"visitor:{i}", "ip:9"), wrong=3)
    assert _dial(rt, ("visitor:new", "ip:9")).s.locked
    assert not _dial(rt, ("visitor:new2", "ip:10")).s.locked


def test_a_passed_check_forgives_the_callers_own_mistakes_and_time_forgives_all():
    now = [1000.0]
    lock = Lockouts(clock=lambda: now[0])
    for _ in range(2):
        lock.fail("auth", ("phone:1", "ip:1"), "C1")
    lock.clear("auth", ("phone:1", "ip:1"), "C1")
    assert lock.count("auth", "phone:1", "C1") == 0 and lock.count("auth", "ip:1", "C1") == 2
    now[0] += WINDOW_S + 1
    assert lock.count("auth", "ip:1", "C1") == 0


def test_wrong_codes_count_across_calls_too():
    rt = Runtime.create()
    c = _customer(rt)
    for n in range(2):
        e = rt.new_call(c["mobile"], callers=("phone:1",))
        e.greet()
        e.handle("block my debit card")
        e.handle(c["debit_card"]["last4"])
        for _ in range(2 if n == 0 else 1):
            e.keypad("000000")
    assert rt.new_call(c["mobile"], callers=("phone:1",)).s.locked


def test_the_lockout_list_stays_on_the_server_when_a_call_moves():
    rt, other = Runtime.create(), Runtime.create()
    e = _dial(rt, ("phone:1",), wrong=1)
    moved, _ = state.load(other, state.dump(rt, e), e.s.call_id)
    assert moved.gate._lockouts is other.lockouts and moved.s.auth_failures == 1


# ------------------------------------------------------------------ new calls and the picker
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "_hits", {})
    monkeypatch.setattr(api, "rt", Runtime.create())
    return TestClient(api.app)


def test_new_calls_are_limited_per_address(client, monkeypatch):
    monkeypatch.setattr(api, "CALLS_PER_MINUTE", 3)
    codes = [client.post("/api/calls", json={"customer_index": 0}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert client.post("/api/calls", json={"customer_index": 0}, headers={"x-forwarded-for": "9.9.9.9"}).status_code == 200


def test_a_full_server_says_so(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_CALLS", 0)
    r = client.post("/api/calls", json={"customer_index": 0})
    assert r.status_code == 503 and "busy" in r.json()["detail"]


def test_the_picker_lists_only_the_few_demo_customers(client):
    assert len(client.get("/api/demo/customers?limit=1000").json()) == 12
    assert len(client.get("/api/demo/customers?limit=-5").json()) == 1


def test_the_health_check_does_not_read_every_record_each_time(client, monkeypatch):
    seen = []
    monkeypatch.setattr(api, "_chain", {"at": 0.0, "ok": False})
    monkeypatch.setattr(api.rt.ledger, "verify", lambda: (seen.append(1), (True, None))[1])
    for _ in range(5):
        assert client.get("/api/health").json()["ledger_chain_ok"] is True
    assert len(seen) == 1


# ------------------------------------------------------------------ staff
def test_staff_sign_in_by_cookie_never_by_address(client, monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    r = client.get("/desk", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/staff?next=/desk"
    assert client.get("/api/analytics?token=s3cret").status_code == 401
    assert client.get("/desk?token=s3cret", follow_redirects=False).status_code == 303
    assert client.post("/api/staff/login", json={"token": "wrong"}).status_code == 401
    r = client.post("/api/staff/login", json={"token": "s3cret"}, headers={"x-forwarded-proto": "https"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie and "s3cret" not in cookie


def test_a_signed_in_browser_opens_the_desk_and_can_sign_out(client, monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    client.post("/api/staff/login", json={"token": "s3cret"})
    assert client.get("/desk").status_code == client.get("/dashboard").status_code == client.get("/api/analytics").status_code == 200
    client.post("/api/staff/logout")
    assert client.get("/api/analytics").status_code == 401


@pytest.mark.parametrize("cookie", ["", "x", "99999999999.abc", f"{int(time.time()) - 10}.x"])
def test_a_made_up_or_old_cookie_is_refused(client, monkeypatch, cookie):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    client.cookies.set("haanji_staff", cookie)
    assert client.get("/api/analytics").status_code == 401


def test_an_expired_pass_with_a_right_signature_is_refused(client, monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    client.cookies.set("haanji_staff", api._staff_pass(int(time.time()) - 1, "s3cret"))
    assert client.get("/api/analytics").status_code == 401


def test_sign_in_tries_are_limited(client, monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "s3cret")
    codes = [client.post("/api/staff/login", json={"token": "no"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
