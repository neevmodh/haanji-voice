"""On serverless hosting every turn may run on another server: the one-time code must follow the call."""
from haanji.runtime import Runtime
from haanji.state import dump, load


def test_a_card_is_blocked_with_a_fresh_server_for_every_turn():
    rt = Runtime.create()
    c = next(v for v in rt.bank._customers.values() if v["debit_card"])
    e = rt.new_call(c["mobile"])
    e.greet()
    cid, token = e.s.call_id, dump(rt, e)

    def turn(act):
        nonlocal token
        rt = Runtime.create()
        e, _ = load(rt, token, cid)
        r = act(rt, e)
        token = dump(rt, e)
        return e, r

    turn(lambda rt, e: e.handle("block my debit card"))
    e, _ = turn(lambda rt, e: e.handle(c["debit_card"]["last4"]))
    assert e.awaiting == "otp"
    fresh = Runtime.create()
    load(fresh, token, cid)
    assert len(fresh.sms_outbox[cid]) == 6                       # the page can show it, whichever server it asks
    e, _ = turn(lambda rt, e: e.keypad(rt.sms_outbox[cid]))
    if e.awaiting == "clarify":
        e, _ = turn(lambda rt, e: e.handle("temporary"))
    assert e.awaiting == "confirm"
    e, r = turn(lambda rt, e: e.handle("yes"))
    assert r.move == "ACT" and len(e.actions) == 1
