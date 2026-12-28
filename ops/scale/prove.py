"""Breaks the bank-scale setup on purpose and checks what a caller would notice. Needs ./up.sh running; about a minute.

    uv run python ops/scale/prove.py

The calls below send no copy of the call from the browser, so a second server can only know a call from Valkey.
Only containers of this setup are stopped, and each is started again.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).parent
URL = f"http://127.0.0.1:{os.environ.get('PORT', '8480')}"
failed = []


def compose(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", *args], cwd=HERE, capture_output=True, text=True)


def check(name: str, ok: bool, seen="") -> None:
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{seen}]" if seen != "" else ""), flush=True)
    if not ok:
        failed.append(name)


class Caller:
    def __init__(self, index: int = 0, visitor: str | None = None):
        self.web = httpx.Client(base_url=URL, timeout=30)
        who = next(c for c in self.web.get("/api/demo/customers").json() if c["index"] == index)
        self.card = re.findall(r"\d{4}", str(who["debit_card_last4_hint"]))[-1]
        self.server = ""
        d = self.post("/api/calls", {"customer_index": index, "visitor": visitor or uuid.uuid4().hex, "lang": "en"})
        self.id = d["call_id"]

    def post(self, path: str, body: dict) -> dict:
        t = time.perf_counter()
        r = self.web.post(path, json=body)
        self.ms = round((time.perf_counter() - t) * 1000)
        self.server, self.code = r.headers.get("x-haanji-server", ""), r.status_code
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else {}

    def say(self, text: str) -> dict:
        d = self.post(f"/api/calls/{self.id}/say", {"text": text})
        return {**d, "text": d.get("text") or (d.get("reply") or {}).get("text", "")}


def sql(db: str, role: str, password: str, line: str) -> str:
    r = compose("exec", "-T", "-e", f"PGPASSWORD={password}", f"{db}-db", "psql", "-h", "127.0.0.1", "-U", role, "-d", db, "-tAc", line)
    return (r.stdout + r.stderr).strip()


def health() -> dict:
    return httpx.get(f"{URL}/api/health", timeout=30).json()


def up(service: str) -> None:
    compose("up", "-d", "--wait", "--no-deps", service)
    time.sleep(6)            # Caddy looks again, and a server asks Valkey again


def ask_to_block(c: Caller) -> dict:
    """Up to the question that needs a yes: who is calling, the code from the (simulated) SMS, which kind of block."""
    d = c.say("please block my debit card")
    for _ in range(5):
        if d.get("awaiting") == "auth":
            d = c.say(c.card)
        elif d.get("awaiting") == "otp":
            code = re.search(r"\d{6}", str(c.web.get(f"/api/calls/{c.id}/sms").json()))[0]
            d = c.post(f"/api/calls/{c.id}/keypad", {"digits": code})
        elif d.get("awaiting") == "confirm":
            break
        else:
            d = c.say("temporary block")
    return d


def main() -> int:
    env = dict(line.split("=", 1) for line in (HERE / ".env").read_text().split())

    print("\nOne server stops in the middle of a card block")
    c = Caller(0)
    d = ask_to_block(c)
    first, tier = c.server, d.get("tier")
    check("the caller is verified and asked for a yes", bool(tier) and d.get("awaiting") == "confirm", d["text"][:90])
    compose("kill", first)
    d = c.say("yes, block it")
    check("the other server goes on with the call", c.code == 200 and c.server != first, f"{first} to {c.server}, {c.ms} ms")
    check("the caller is still verified and the card is blocked", d.get("tier") == tier and "block" in d["text"].lower() and bool(re.search(r"\d{4}", d["text"])), d["text"][:110])
    up(first)
    h = health()
    check("one unbroken audit record", h.get("ledger_chain_ok") is True, f"{h.get('ledger_store')}, encrypted {h.get('ledger_encrypted')}")

    print("\nWhat the app's own logins may do")
    app = ("records", "haanji_app", env["RECORDS_APP"])
    reader = ("bank", "haanji_bank_reader", env["BANK_READER"])
    check("read the audit record", sql(*app, "SELECT count(*) > 0 FROM haanji_events") == "t")
    for name, who, line in (("change an audit row", app, "UPDATE haanji_events SET payload='x'"), ("delete an audit row", app, "DELETE FROM haanji_events"),
                            ("add a row without the chain", app, "INSERT INTO haanji_events(ts,call_id,event,payload,prev_hash,hash) VALUES ('','','','','','')"),
                            ("empty the table", app, "TRUNCATE haanji_events"), ("make a table", app, "CREATE TABLE x(a int)"),
                            ("change a bank record", reader, "UPDATE customers SET mobile='x'"), ("delete bank data", reader, "DELETE FROM transactions")):
        got = sql(*who, line)
        check(f"refused: {name}", "permission denied" in got, got.splitlines()[0][:80] if got else "no answer")
    got = compose("exec", "-T", "-e", f"PGPASSWORD={env['RECORDS_APP']}", "bank-db", "psql", "host=records-db user=haanji_app dbname=records sslmode=disable", "-tAc", "SELECT 1")
    check("refused: the bank's network reaching the records", got.returncode != 0)

    print("\nWrong codes counted on both servers together")
    visitor, c = uuid.uuid4().hex, Caller(1)
    for n in range(3):
        c = Caller(1, visitor)
        if n == 1:
            compose("stop", "-t", "2", c.server)          # the next tries go to the other server
        c.say("what is my balance")
        c.say("0000")
    c = Caller(1, visitor)
    c.say("what is my balance")
    d = c.say(c.card)
    check("a fourth try is refused even with the right digits", not d.get("tier"), d["text"][:90])
    compose("up", "-d", "--wait", "--no-deps", "app1", "app2")
    time.sleep(6)

    print("\nValkey stops")
    c = Caller(2)
    compose("stop", "-t", "2", "valkey")
    d = c.say("what is the interest rate on a 2 year fixed deposit")
    check("the call goes on", c.code == 200 and "%" in d["text"] or "percent" in d["text"], f"{c.ms} ms, {d['text'][:60]}")
    check("the health check says so", health().get("shared") == "down")
    up("valkey")
    c.say("thank you")
    check("it is used again when it is back", health().get("shared") == "ok")

    print("\nThe records database stops just before the yes")
    c = Caller(3)
    check("the caller is asked for a yes", ask_to_block(c).get("awaiting") == "confirm")
    compose("stop", "-t", "5", "records-db")
    d = c.say("yes, block it")
    check("no card action without a record", "ref" not in d.get("text", "").lower() and "is now blocked" not in d.get("text", "").lower(), f"HTTP {c.code}, {c.ms} ms, {d['text'][:90]}")
    up("records-db")
    ran = httpx.get(f"{URL}/api/health", timeout=30).json()
    check("the audit record is whole afterwards", ran.get("ledger_chain_ok") is True)

    print("\n" + (f"{len(failed)} FAILED: " + "; ".join(failed) if failed else "all passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
