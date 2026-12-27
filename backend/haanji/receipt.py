"""The caller's receipt: what happened in a call, built only from the call's ledger.

It is read from the record and not from what the agent said, so it cannot claim an action the bank did not confirm.
It holds no names, balances or caller sentences: only sources, reference numbers and the last digits already spoken.
"""
from __future__ import annotations

import re

from haanji.dialogue.specialists import SPECIALISTS


def call_ref(call_id: str) -> str:
    """A reference short enough to say aloud. It is the start of the call's own id, so staff find the call by it."""
    return re.sub(r"^CALL|[^A-Za-z0-9]", "", call_id)[:6].upper()


_TOPICS = {"balance": "account balance", "transactions": "transactions", "fd_info": "own fixed deposit", "loan_info": "own loan", "credit_card_info": "own credit card",
           "debit_card_status": "debit card", "block_card": "card block", "unblock_card": "card unblock", "card_channel": "card settings", "fraud_report": "fraud report",
           "kb_question": "bank products and rates", "human": "asked for a person", "relationship_summary": "all products held"}


def build(events: list[dict], chain_ok: bool) -> dict:
    rows = [(e["event"], e["payload"]) for e in events]
    visited = list(dict.fromkeys(SPECIALISTS[p["to"]].name for n, p in rows if n == "specialist" and p.get("to") in SPECIALISTS))
    sources = list(dict.fromkeys(c for n, p in rows if n == "turn" and p.get("role") == "agent" for c in p.get("citations") or []))
    actions = []
    for n, p in rows:
        d = p.get("data") or {}
        if n == "gate_decision" and p.get("kind") == "EXECUTED" and d.get("ok") and d.get("ref_id"):
            detail = d.get("detail") or {}
            actions.append({"action": (p.get("tool") or "").replace("_", " "), "ref_id": d["ref_id"], "last4": detail.get("last4"),
                            "status": str(detail.get("status") or "").replace("_", " ").lower() or None})
    handoff = next((p for n, p in reversed(rows) if n == "handoff"), None)
    asked = list(dict.fromkeys(_TOPICS[p["intent"]] for n, p in rows if n == "turn" and p.get("role") == "caller" and p.get("intent") in _TOPICS))
    done = "; ".join(f"{a['action']} done, {a['ref_id']}" for a in actions) or "nothing was changed"
    return {
        "reference": call_ref(events[0]["call_id"]) if events else None,
        "summary": f"Asked about: {', '.join(asked) or 'nothing recorded'}. Result: {done}" + (f"; passed to the {str(handoff['department']).lower()} team" if handoff and handoff.get("department") else "") + ".",
        "specialists": visited,
        "sources": ["Simulated bank record" if s == "SIMULATED_CBS" else s for s in sources],
        "actions": actions,
        "refused": sum(n == "security_event" or (n == "gate_decision" and p.get("kind") == "DENIED") for n, p in rows),
        "transferred_to": (handoff or {}).get("department"),
        "record": {"events": len(events), "verified": bool(chain_ok)},
        "source": "SIMULATED_CBS",
    }
