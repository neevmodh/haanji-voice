"""The caller's receipt: what happened in a call, built only from the call's ledger.

It is read from the record and not from what the agent said, so it cannot claim an action the bank did not confirm.
It holds no names, balances or caller sentences: only sources, reference numbers and the last digits already spoken.
"""
from __future__ import annotations

from haanji.dialogue.specialists import SPECIALISTS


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
    return {
        "specialists": visited,
        "sources": ["Simulated bank record" if s == "SIMULATED_CBS" else s for s in sources],
        "actions": actions,
        "refused": sum(n == "security_event" or (n == "gate_decision" and p.get("kind") == "DENIED") for n, p in rows),
        "transferred_to": (handoff or {}).get("department"),
        "record": {"events": len(events), "verified": bool(chain_ok)},
        "source": "SIMULATED_CBS",
    }
