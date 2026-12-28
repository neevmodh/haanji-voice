"""The bank in its own database, and logins that can do no more than they need. Runs with HAANJI_TEST_DATABASE_URL, a
database this test may write to; it makes a schema of its own there and removes it."""
import json
import os
import uuid

import pytest

from haanji.bank_sim.core import DEFAULT_DATA, SimulatedCoreBanking
from haanji.ledger import CallLedger
from haanji.ledger.store import is_database_url

URL = os.environ.get("HAANJI_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not is_database_url(URL), reason="set HAANJI_TEST_DATABASE_URL to run")


@pytest.fixture
def place():
    import psycopg
    schema, role, word = f"t_{uuid.uuid4().hex[:8]}", f"r_{uuid.uuid4().hex[:8]}", uuid.uuid4().hex
    c = psycopg.connect(URL, autocommit=True)
    c.execute(f"CREATE SCHEMA {schema}")
    c.execute(f"CREATE ROLE {role} LOGIN PASSWORD '{word}'")
    c.execute(f"GRANT USAGE ON SCHEMA {schema} TO {role}")
    join = "&" if "?" in URL else "?"
    owner = f"{URL}{join}options=-csearch_path%3D{schema}"
    rest = URL.split("@", 1)[1]
    app = f"postgresql://{role}:{word}@{rest}{join}options=-csearch_path%3D{schema}"
    yield c, schema, role, owner, app
    c.execute(f"DROP SCHEMA {schema} CASCADE")
    c.execute(f"DROP ROLE {role}")
    c.close()


def test_the_bank_reads_the_same_from_its_database(place, monkeypatch):
    import psycopg
    from haanji.bank_sim.database import DatabaseCoreBanking, fill
    c, schema, role, owner, app = place
    with psycopg.connect(owner, autocommit=True) as o:
        assert fill(o, json.loads(DEFAULT_DATA.read_text())) == 100 and fill(o, {}) == 0
        o.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {role}")
    monkeypatch.setenv("HAANJI_BANK_DATABASE_URL", app)
    db = SimulatedCoreBanking.load()
    monkeypatch.delenv("HAANJI_BANK_DATABASE_URL")
    plain = SimulatedCoreBanking.load()
    assert isinstance(db, DatabaseCoreBanking) and db.as_of == plain.as_of
    assert list(db._customers.values()) == list(plain._customers.values())
    for cif, cust in plain._customers.items():
        assert db.cif_for_mobile(cust["mobile"]) == cif
        for a in plain.accounts(cif):
            assert db.transactions(cif, a["account_number"], n=None) == plain.transactions(cif, a["account_number"], n=None)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db._customers._db.rows("UPDATE customers SET mobile='x' RETURNING 1")


def test_a_blocked_card_stays_in_that_call(place, monkeypatch):
    import psycopg
    from haanji.bank_sim.database import DatabaseCoreBanking, fill
    from haanji.runtime import Runtime
    c, schema, role, owner, app = place
    with psycopg.connect(owner, autocommit=True) as o:
        fill(o, json.loads(DEFAULT_DATA.read_text()))
        o.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {role}")
    rt = Runtime.create(bank=DatabaseCoreBanking(app))
    who = next(v for v in rt.bank._customers.values() if v["debit_card"])
    e, other = (rt.new_call(who["mobile"], bank=rt.bank_for(v)) for v in ("visitor-1", "visitor-2"))
    ref = e.gate._bank.block_card(who["cif_id"], "debit", who["debit_card"]["last4"], "temporary").ref_id
    assert ref != "BLK-88213"                                  # another server starts from its own number
    assert e.gate._bank.debit_card(who["cif_id"])["status"] != who["debit_card"]["status"]
    assert other.gate._bank.debit_card(who["cif_id"])["status"] == who["debit_card"]["status"]


def test_the_app_can_add_to_the_record_but_never_change_it(place, monkeypatch):
    import psycopg
    c, schema, role, owner, app = place
    table = "haanji_events"
    CallLedger(owner, table=table)
    c.execute(f"REVOKE ALL ON FUNCTION {schema}.{table}_append(text[],text[],text[],text[],bigint) FROM PUBLIC")
    c.execute(f"ALTER FUNCTION {schema}.{table}_append(text[],text[],text[],text[],bigint) SECURITY DEFINER SET search_path = {schema}, pg_temp")
    c.execute(f"GRANT EXECUTE ON FUNCTION {schema}.{table}_append(text[],text[],text[],text[],bigint) TO {role}")
    c.execute(f"GRANT SELECT ON {schema}.{table} TO {role}")
    monkeypatch.setenv("HAANJI_DB_READY", "1")
    ledger = CallLedger(app, table=table)
    ledger.append("turn", {"call_id": "CALL-1", "caller": "hello"})
    assert ledger.verify() == (True, None) and len(ledger.events("CALL-1")) == 1 and ledger.ready()
    for line in (f"UPDATE {table} SET payload='x'", f"DELETE FROM {table}", f"TRUNCATE {table}",
                 f"INSERT INTO {table}(ts,call_id,event,payload,prev_hash,hash) VALUES ('','','','','','')"):
        with psycopg.connect(app, autocommit=True) as a, pytest.raises(psycopg.errors.InsufficientPrivilege):
            a.execute(line)
