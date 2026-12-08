"""HTTP API for the browser call screen and the agent desk.

Run: uv run uvicorn haanji.api:app --reload --app-dir backend
"""
from __future__ import annotations

import os
import threading
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from haanji.dialogue.engine import CallEngine, Reply
from haanji.runtime import Runtime

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
LEDGER_PATH = os.environ.get("HAANJI_LEDGER", str(Path(__file__).resolve().parents[2] / "haanji_ledger.sqlite"))

app = FastAPI(title="HaanJi", version="0.1.0",
              description="Multilingual inbound voice agent. Core banking is SIMULATED.")
rt = Runtime.create(LEDGER_PATH)
calls: dict[str, CallEngine] = {}
_lock = threading.Lock()


class StartCall(BaseModel):
    customer_index: int | None = Field(None, description="demo: which synthetic customer is calling")
    caller_mobile: str | None = None


class Say(BaseModel):
    text: str = Field(..., max_length=500)


class Keypad(BaseModel):
    digits: str = Field(..., pattern=r"^\d{4,8}$")


def _reply(e: CallEngine, r: Reply) -> dict:
    return {**asdict(r), "call_id": e.s.call_id, "tier": int(e.s.tier), "awaiting": e.awaiting,
            "ended": e.ended, "outcome": e.outcome, "source": "SIMULATED_CBS"}


def _call(call_id: str) -> CallEngine:
    e = calls.get(call_id)
    if not e:
        raise HTTPException(404, "unknown call")
    return e


@app.get("/api/health")
def health():
    return {"ok": True, "ledger_chain_ok": rt.ledger.verify()[0], "core_banking": "SIMULATED"}


@app.get("/api/demo/customers")
def demo_customers(limit: int = 12):
    """Demo picker only: who can 'call'. Shows masked data, plus the verification hint a real caller would know."""
    out = []
    for i, c in enumerate(list(rt.bank._customers.values())[:limit]):
        out.append({"index": i, "first_name": c["name"].split()[0], "mobile_masked": c["mobile"][:2] + "XXXXXX" + c["mobile"][-2:],
                    "accounts": len(c["savings_accounts"]), "has_fd": bool(c["fd"]), "has_loan": bool(c["loan"]),
                    "has_credit_card": bool(c["credit_card"]), "debit_card_last4_hint": c["debit_card"]["last4"]})
    return out


@app.post("/api/calls")
def start_call(body: StartCall):
    mobile = body.caller_mobile
    if body.customer_index is not None:
        mobile = list(rt.bank._customers.values())[body.customer_index % len(rt.bank._customers)]["mobile"]
    with _lock:
        e = rt.new_call(mobile)
        calls[e.s.call_id] = e
    return _reply(e, e.greet())


@app.post("/api/calls/{call_id}/say")
def say(call_id: str, body: Say):
    e = _call(call_id)
    with _lock:
        return _reply(e, e.handle(body.text))


@app.post("/api/calls/{call_id}/keypad")
def keypad(call_id: str, body: Keypad):
    e = _call(call_id)
    with _lock:
        return _reply(e, e.keypad(body.digits))


@app.get("/api/calls/{call_id}/sms")
def sms(call_id: str):
    """SIMULATED SMS inbox of the caller's phone (stands in for the bank's OTP delivery)."""
    _call(call_id)
    code = rt.sms_outbox.get(call_id)
    return {"messages": [f"AU Bank: {code} is your one-time code for this call. Never share it."] if code else []}


@app.post("/api/calls/{call_id}/hangup")
def hangup(call_id: str):
    e = _call(call_id)
    with _lock:
        e.hangup()
    return {"ended": True, "outcome": e.outcome}


@app.get("/api/ledger/{call_id}")
def ledger(call_id: str):
    return {"events": rt.ledger.events(call_id), "chain_ok": rt.ledger.verify()[0]}


if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")
