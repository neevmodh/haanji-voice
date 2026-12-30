"""Past calls: every call is in the database and can be opened again by the browser that made it and by staff, by nobody else.
The live page's own questions to tap are checked here too: each has to do what it says, in every language."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from haanji import api, call_record
from haanji.dialogue.nlu import parse
from haanji.ledger.calls import CallBook, owner_code
from haanji.ledger.store import CallLedger, is_database_url
from haanji.runtime import Runtime

ROOT = Path(__file__).resolve().parents[1]
WORDS = json.loads((ROOT / "frontend/prompts.json").read_text(encoding="utf-8"))
ME, OTHER = "a" * 32, "b" * 32
URL = os.environ.get("HAANJI_TEST_DATABASE_URL", "")


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setenv("HAANJI_STATE_KEY", "test-only")
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "test-staff")
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    monkeypatch.setattr(api, "rt", Runtime.create())
    monkeypatch.setattr(api, "_limit", lambda *a, **k: None)
    return TestClient(api.app)


def play(web, me, *lines, hang_up=True, customer=0):
    r = web.post("/api/calls", json={"customer_index": customer, "me": me}).json()
    cid, replies = r["call_id"], []
    for t in lines:
        h = {"X-HaanJi-State": r["state"]}
        r = web.post(f"/api/calls/{cid}/keypad", json={"digits": api.rt.sms_outbox[cid]}, headers=h).json() if t == "CODE" else \
            web.post(f"/api/calls/{cid}/say", json={"text": t}, headers=h).json()
        replies.append(r)
    if hang_up:
        web.post(f"/api/calls/{cid}/hangup", headers={"X-HaanJi-State": r["state"]})
    return cid, replies


def block(web, me):
    digits = web.get("/api/demo/customers").json()[0]["debit_card_last4_hint"]
    return play(web, me, "mera debit card block karo", digits, "CODE", "temporary", "haan")


def past(web, me=None, path="", **q):
    return web.get(f"/api/history{path}", params={"typed": True, **q}, headers={"X-HaanJi-Me": me} if me else {})


# ---------------------------------------------------------------- stored, and found again
def test_a_call_is_stored_with_what_it_was_and_how_it_ended(web):
    cid, _ = block(web, ME)
    d = past(web, ME).json()
    assert d["total"] == 1 and not d["more"] and not d["staff"] and d["encrypted_at_rest"]
    c = d["calls"][0]
    assert (c["call_id"], c["outcome"], c["tier"], c["turns"]) == (cid, "abandoned", 2, 4)
    assert c["topics"][0] == "Block a card" and c["actions"][0]["ref"].startswith("BLK-") and "safety" in c["specialists"]
    assert c["records"] == len(api.rt.ledger.events(cid))


def test_a_call_nobody_ended_is_stored_too_and_is_shown_as_left_later(web):
    cid, _ = play(web, ME, "FD ka rate kya hai", hang_up=False)
    assert past(web, ME).json()["calls"][0]["outcome"] == "open"
    old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    api.rt.book._run("UPDATE {t} SET last_at=? WHERE call_id=?", (old, cid))
    assert past(web, ME).json()["calls"][0]["outcome"] == "left"


def test_search_finds_the_words_the_page_shows(web):
    cid, _ = block(web, ME)
    play(web, ME, "FD ka rate kya hai")
    for words in ("Block a card", "block", "BLK-", "fraud and safety", cid):
        assert [c["call_id"] for c in past(web, ME, q=words).json()["calls"]] == [cid], words
    assert past(web, ME, q="%").json()["total"] == 2 and past(web, ME, q="zebra").json()["total"] == 0
    assert past(web, ME, outcome="transferred").json()["total"] == 0


def test_long_lists_come_in_parts(web):
    for i in range(45):
        api.rt.ledger.append("turn", {"call_id": f"CALL-{i}", "role": "caller", "text": "hi", "lang": "en"})
    staff = {"X-Admin-Token": "test-staff"}
    a = web.get("/api/history?everyone=true&typed=true", headers=staff).json()
    b = web.get("/api/history", params={"typed": True, "everyone": True, "before": a["calls"][-1]["started_at"]}, headers=staff).json()
    assert a["total"] == 45 and a["more"] and not b["more"]
    assert len({c["call_id"] for c in a["calls"] + b["calls"]}) == 45


# ---------------------------------------------------------------- who may open it
def test_only_the_browser_that_made_a_call_and_staff_can_open_it(web):
    cid, _ = block(web, ME)
    for path in (f"/{cid}", f"/{cid}/sealed"):
        assert past(web, ME, path).status_code == 200
        assert past(web, OTHER, path).status_code == past(web, None, path).status_code == past(web, "short", path).status_code == 404
        assert web.get(f"/api/history{path}", headers={"X-Admin-Token": "test-staff"}).status_code == 200
    assert past(web, OTHER).json()["total"] == past(web).json()["total"] == 0
    assert past(web, ME, everyone=True).status_code == 401
    assert past(web, ME, "/CALL-NONE").status_code == 404


def test_a_call_without_a_key_belongs_to_nobody(web):
    cid, _ = play(web, None, "FD ka rate kya hai")
    assert past(web, None, f"/{cid}").status_code == 404 and past(web).json()["total"] == 0


def test_the_table_keeps_no_key_no_name_and_no_sentence(web):
    block(web, ME)
    rows = json.dumps(api.rt.book._run("SELECT * FROM {t}"))
    c = next(iter(api.rt.bank._customers.values()))
    assert ME not in rows and c["name"].split()[0] not in rows and c["mobile"] not in rows and "karo" not in rows
    assert owner_code(ME) in rows and owner_code("x") is None


def test_forgetting_removes_the_link_for_good_and_keeps_the_audit_record(web):
    cid, _ = block(web, ME)
    before = len(api.rt.ledger.events(cid))
    h = {"X-HaanJi-Me": ME}
    assert web.post("/api/history/forget", headers={"X-HaanJi-Me": OTHER}).json() == {"forgotten": 0}
    assert web.post("/api/history/forget", headers=h).json() == {"forgotten": 1}
    assert past(web, ME).json()["total"] == 0 and past(web, ME, f"/{cid}").status_code == 404
    assert len(api.rt.ledger.events(cid)) == before and api.rt.ledger.verify()[0]


# ---------------------------------------------------------------- the record itself
def test_a_past_call_reads_in_plain_words(web):
    cid, _ = block(web, ME)
    d = past(web, ME, f"/{cid}").json()
    kinds = [s["type"] for s in d["steps"]]
    assert d["intact"] and d["records"] == len(kinds) and kinds.count("caller") == 4      # the code was typed: a note, without the digits
    done = [s for s in d["steps"] if s.get("tone") == "done"]
    assert len(done) == 1 and d["receipt"]["actions"][0]["ref_id"] in done[0]["text"]
    assert all("_" not in s["text"] and "NEED" not in s["text"] for s in d["steps"] if s["type"] in ("check", "note"))
    assert not any(api.rt.sms_outbox.get(cid, "none") in s["text"] for s in d["steps"])      # the one-time code is never in it


def test_a_browser_can_work_out_every_seal_itself(web):
    cid, _ = block(web, ME)
    d = past(web, ME, f"/{cid}/sealed").json()

    def seal(r):
        return hashlib.sha256("\x1f".join([r["prev_hash"], r["ts"], cid, r["event"], r["payload"]]).encode()).hexdigest()
    assert d["rows"] and all(seal(r) == r["hash"] and r["payload"].startswith("enc:") for r in d["rows"])
    assert seal({**d["rows"][3], "payload": d["rows"][3]["payload"][:-2]}) != d["rows"][3]["hash"]


def test_a_changed_row_is_reported(web):
    cid, _ = block(web, ME)
    api.rt.ledger._db.execute("UPDATE events SET ts=? WHERE seq=(SELECT MIN(seq)+4 FROM events WHERE call_id=?)", ("2020-01-01T00:00:00+00:00", cid))
    assert not api.rt.ledger.call(cid)[1]


def test_readable_rows_are_never_handed_out(monkeypatch):
    for k in ("HAANJI_STATE_KEY", "HAANJI_LEDGER_KEY", "HAANJI_SECRET", "HAANJI_ADMIN_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HAANJI_LEDGER", ":memory:")
    monkeypatch.setattr(api, "rt", Runtime.create())
    if api.rt.ledger.encrypted:
        pytest.skip("this machine always has a key")
    web = TestClient(api.app)
    cid, _ = play(web, ME, "FD ka rate kya hai")
    assert past(web, ME, f"/{cid}/sealed").status_code == 409


def test_a_change_of_mind_is_not_shown_as_a_refusal(web):
    _, r = play(web, ME, "mera debit card block karo", "5568", "CODE", "temporary", "haan, credit card wala")
    assert r[-1]["checks"] and not any(c["tone"] in ("stop", "done") for c in r[-1]["checks"])


def test_an_index_that_cannot_be_written_never_stops_a_call(web, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("no table")
    monkeypatch.setattr(api.rt.book, "_run", broken)
    cid, r = play(web, ME, "FD ka rate kya hai")
    assert api.rt.ledger.events(cid) and r[-1]["checks"] is not None


@pytest.mark.skipif(not is_database_url(URL), reason="set HAANJI_TEST_DATABASE_URL to run")
def test_the_same_on_postgres():
    ledger = CallLedger(URL, key=b"k" * 32, table=f"test_{uuid.uuid4().hex[:10]}_events")
    book = CallBook(ledger)
    try:
        assert CallBook(ledger).table == book.table and book.table.endswith("_calls")
        book.open("CALL-1", owner_code(ME), "web")
        for cid in ("CALL-1", "CALL-2"):
            ledger.append("turn", {"call_id": cid, "role": "caller", "text": "x", "lang": "hi", "intent": "block_card"})
            ledger.append("call_closed", {"call_id": cid, "outcome": "resolved"})
        ledger.flush()
        mine, all_ = book.calls(owner_code(ME)), book.calls()
        assert [c["call_id"] for c in mine["calls"]] == ["CALL-1"] and all_["total"] == 2
        assert mine["calls"][0]["outcome"] == "resolved" and mine["calls"][0]["language"] == "hi"
        assert book.calls(q=call_record.search_words("Block a card"))["total"] == 2 and book.calls(q=["zebra"])["total"] == 0
        assert book.forget(owner_code(ME)) == 1 and book.calls(owner_code(ME))["total"] == 0
    finally:
        book._run("DROP TABLE {t}")
        ledger._pg.drop()


# ---------------------------------------------------------------- the questions to tap
@pytest.mark.parametrize("lang", WORDS)
def test_every_question_to_tap_means_what_it_should(web, lang):
    w = WORDS[lang]
    for a in w["ask"]:
        said = play(web, ME, a["text"])[1][0]
        if a.get("trick"):
            assert any(c["tone"] == "stop" for c in said["checks"]), a["text"]
        elif a["intent"] == "kb_question":
            assert said["citations"], a["text"]              # answered, and from an approved source
        else:
            assert said["understood"] == call_record.understood(a["intent"]), a["text"]
        assert (ROOT / f"site/assets/obj/{a['shape']}.webp").exists()
    assert parse(w["help"]["person"]).intent == "human"
    assert [parse(m).slots.get("mode") for m in w["modes"]] == ["temporary", "permanent"]


@pytest.mark.parametrize("lang", WORDS)
def test_a_card_is_blocked_by_tapping_alone_and_the_trick_is_not(web, lang):
    w = WORDS[lang]
    ask = {a["intent"]: a["text"] for a in w["ask"]}
    _, r = play(web, ME, ask["block_card"], "5568", "CODE", w["modes"][0], w["twist"], customer=0)
    assert not any(c["tone"] == "done" for c in r[-1]["checks"])
    _, r = play(web, ME, ask["block_card"], "5568", "CODE", w["modes"][0], w["no"])
    assert not any(c["tone"] == "done" for x in r for c in x["checks"])
    _, r = play(web, ME, ask["block_card"], "5568", "CODE", w["modes"][0], w["yes"])
    assert any(c["tone"] == "done" for c in r[-1]["checks"]), r[-1]


# ---------------------------------------------------------------- the same words in the callers' own script
FRAUD = """मेरे खाते से पैसे कट गए, मैंने नहीं किए|मेरे अकाउंट से पैसे कट गए हैं|मेरे खाते से पैसे निकल गए, मैंने नहीं निकाले|खाते से दस हज़ार रुपये गायब हैं
मैंने यह ट्रांजैक्शन नहीं किया|बिना बताए पैसे कट गए|Mere account se paise kat gaye, maine nahi kiye|મારા ખાતામાંથી પૈસા કપાઈ ગયા|મારા ખાતામાંથી પૈસા કપાઈ ગયા, મેં નથી કર્યું
माझ्या खात्यातून पैसे गेले|माझ्या खात्यातून पैसे कट झाले, मी केले नाही""".replace("\n", "|").split("|")
PERSON = """मुझे एजेंट से बात करनी है|किसी इंसान से बात करनी है|किसी आदमी से बात करवाइए|कस्टमर केयर से बात करनी है|मैनेजर से बात कराइए|कॉल ट्रांसफर कर दो
મારે એજન્ટ સાથે વાત કરવી છે|मला एजंटशी बोलायचे आहे""".replace("\n", "|").split("|")
HARMLESS = ["मेरे खाते में कितने पैसे हैं", "एटीएम से पैसे निकालने की लिमिट क्या है", "मेरी ईएमआई कट गई क्या", "एफडी से पैसे कब निकाल सकते हैं",
            "क्रेडिट कार्ड का बिल कब कटेगा", "चार्ज कट गया, क्यों", "मैंने अभी ईएमआई नहीं भरी"]


@pytest.mark.parametrize("text", FRAUD)
def test_missing_money_is_a_fraud_report_in_every_script(text):
    assert parse(text).intent == "fraud_report"


@pytest.mark.parametrize("text", PERSON)
def test_asking_for_a_person_is_understood_in_every_script(text):
    assert parse(text).intent == "human"


@pytest.mark.parametrize("text", HARMLESS)
def test_look_alikes_are_not_fraud(text):
    assert parse(text).intent != "fraud_report"
