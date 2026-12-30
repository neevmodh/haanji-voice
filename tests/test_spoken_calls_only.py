"""The lists on the website show phone and web calls with a voice in them. Calls that were only typed, mostly our own tests,
stay in the database and open by their number."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from haanji import api, desk
from tests.test_call_history import ME, past, play, web  # noqa: F401

STAFF = {"X-Admin-Token": "test-staff"}


def spoken(web, me, *lines):  # noqa: F811
    cid, _ = play(web, me, *lines)
    api.rt.ledger.append("latency", {"call_id": cid, "stt": 200, "engine": 5, "tts": 300})
    return cid


def ids(answer):
    return [c["call_id"] for c in answer.json()["calls"]]


def test_the_engineer_view_lists_only_calls_with_a_voice(web):  # noqa: F811
    voice, typed = spoken(web, ME, "FD ka rate kya hai"), play(web, ME, "FD ka rate kya hai")[0]
    assert ids(web.get("/api/trace", headers=STAFF)) == [voice]
    assert web.get(f"/api/trace/{typed}", headers=STAFF).status_code == 200


def test_past_calls_lists_only_calls_with_a_voice(web):  # noqa: F811
    voice, typed = spoken(web, ME, "FD ka rate kya hai"), play(web, ME, "FD ka rate kya hai")[0]
    mine = past(web, ME, typed=False)
    assert ids(mine) == [voice] and mine.json()["total"] == 1 and mine.json()["typed_calls"] == 1
    everyone = web.get("/api/history", params={"everyone": True}, headers=STAFF)
    assert ids(everyone) == [voice] and everyone.json()["total"] == 1
    assert set(ids(past(web, ME))) == {voice, typed}
    assert past(web, ME, path=f"/{typed}").status_code == 200


def test_a_phone_call_is_listed_from_its_first_words(web):  # noqa: F811
    api.rt.book.open("CALL-PHONE", None, "phone")
    api.rt.ledger.append("turn", {"call_id": "CALL-PHONE", "role": "caller", "text": "hi", "lang": "en"})
    assert ids(web.get("/api/trace", headers=STAFF)) == ["CALL-PHONE"]


def test_the_staff_summary_is_not_a_block_of_the_replay(web):  # noqa: F811
    cid = spoken(web, ME, "FD ka rate kya hai")
    before = past(web, ME, path=f"/{cid}").json()
    api.rt.ledger.append("llm_turn", {"call_id": cid, "kind": "summary", "model": "m", "ms": 900})
    api.rt.ledger.append("call_summary", {"call_id": cid, "asked": "FD rate"})
    after = past(web, ME, path=f"/{cid}").json()
    assert after["steps"] == before["steps"] and after["records"] == before["records"] + 2


def test_the_desk_drops_old_typed_transfers_and_keeps_new_ones(web):  # noqa: F811
    voice, typed = spoken(web, ME, "kisi insaan se baat karni hai"), play(web, ME, "kisi insaan se baat karni hai")[0]
    seen = {i["call_id"] for i in web.get("/api/desk/queue", headers=STAFF).json()["items"]}
    assert seen == {voice, typed}
    api.rt.book._run("UPDATE {t} SET channel=NULL")            # calls from before the channel was stored
    later, items = datetime.now(timezone.utc) + timedelta(hours=2), desk.queue(api.rt.ledger.events())
    assert [i["call_id"] for i in desk.spoken(items, api.rt.book.only_typed(), later)] == [voice]
