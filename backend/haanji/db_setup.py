"""`haanji db-setup`: makes the tables with the owner's login, then gives the app's logins only what they need.

- Records: the app may read audit rows and add them through one function that keeps the hash chain. It cannot insert a row
  of its own, change one or delete one. The list of calls (an index, not evidence) can be updated.
- Bank: the app may read. Nothing else.

HAANJI_DATABASE_OWNER_URL and HAANJI_BANK_OWNER_URL name the owners; the app's servers never have them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def records(owner_url: str, app: str = "haanji_app", table: str = "haanji_events") -> None:
    import psycopg
    from psycopg import sql

    from haanji.ledger import CallLedger
    from haanji.ledger.calls import CallBook
    ledger = CallLedger(owner_url, table=table)
    book = CallBook(ledger)
    n = {"t": sql.Identifier(table), "b": sql.Identifier(book.table), "f": sql.Identifier(f"{table}_append"), "app": sql.Identifier(app)}
    with psycopg.connect(owner_url, autocommit=True) as c:
        for line in ("REVOKE CREATE ON SCHEMA public FROM PUBLIC",
                     "ALTER FUNCTION {f}(text[], text[], text[], text[], bigint) SECURITY DEFINER SET search_path = public, pg_temp",
                     "REVOKE ALL ON FUNCTION {f}(text[], text[], text[], text[], bigint) FROM PUBLIC",
                     "GRANT EXECUTE ON FUNCTION {f}(text[], text[], text[], text[], bigint) TO {app}",
                     "REVOKE ALL ON {t}, {b} FROM {app}", "GRANT SELECT ON {t} TO {app}", "GRANT SELECT, INSERT, UPDATE ON {b} TO {app}"):
            c.execute(sql.SQL(line).format(**n))
    ledger._pg._conn.close()


def bank(owner_url: str, data_file: Path | None = None, reader: str = "haanji_bank_reader") -> int:
    import psycopg
    from psycopg import sql

    from haanji.bank_sim.core import DEFAULT_DATA
    from haanji.bank_sim.database import fill
    with psycopg.connect(owner_url, autocommit=True) as c:
        n = fill(c, json.loads(Path(data_file or DEFAULT_DATA).read_text()))
        c.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        c.execute(sql.SQL("GRANT SELECT ON bank_info, customers, transactions TO {}").format(sql.Identifier(reader)))
    return n


def main() -> int:
    done = []
    if url := os.environ.get("HAANJI_DATABASE_OWNER_URL"):
        records(url)
        done.append("records")
    if url := os.environ.get("HAANJI_BANK_OWNER_URL"):
        done.append(f"bank ({bank(url, os.environ.get('HAANJI_BANK_DATA') or None)} new customers)")
    print("ready: " + ", ".join(done) if done else "set HAANJI_DATABASE_OWNER_URL or HAANJI_BANK_OWNER_URL")
    return 0 if done else 1
