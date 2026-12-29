"""One call as a person can read it: who said what, and what the bank's own checks decided in between.

Every line comes from one record of the call's ledger, by fixed rules. No model writes any of it. Values that a caller did not
hear on the call (all balances of a customer, for example) stay in the encrypted record and are not repeated here.
"""
from __future__ import annotations

from datetime import datetime

from haanji.dialogue.specialists import SPECIALISTS
from haanji.gate.policy import TOOLS
from haanji.ledger.calls import SMALL_TALK, wait_ms

TOOL_WORDS = {
    "get_balance": "read the balance", "get_fixed_deposit": "read the fixed deposit", "get_loan": "read the loan",
    "get_credit_card": "read the credit card dues", "get_debit_card": "read the debit card", "get_transactions": "read the last payments",
    "get_relationship_summary": "read which products the caller has", "block_card": "block the card", "unblock_card": "unblock the card",
    "create_lead": "note a request for a call", "set_card_channel": "change where the card works", "send_sms": "send the details by SMS",
}
assert set(TOOL_WORDS) == {*TOOLS, "send_sms"}        # a new tool needs its words here
TOPIC_WORDS = {
    "balance": "Account balance", "transactions": "Last payments", "relationship_summary": "All products", "block_card": "Block a card",
    "unblock_card": "Unblock a card", "card_channel": "Card switches", "debit_card_status": "Debit card", "credit_card_info": "Credit card dues",
    "loan_info": "Loan and EMI", "fd_info": "Fixed deposit", "fd_maturity_amount": "Fixed deposit at maturity", "kb_question": "Product question",
    "fraud_report": "Fraud report", "scam_alert": "Possible scam", "social_engineering": "Request against the rules",
    "secret_request": "Asked for a secret", "human": "Talk to a person", "apply_product": "New product", "bereavement": "Death of a customer",
    "account_service": "Account service", "send_money": "Asked to send money", "block_modes": "Kinds of card block", "capabilities": "What HaanJi can do", "sms_request": "Details by SMS",
}
_REASONS = {
    "only to the registered number": "Refused: details go only to the registered number.",
    "no messages from this line": "This line cannot send messages.",
    "message limit reached": "Refused: three messages were already sent on this call.",
    "nothing to send": "There is nothing to send yet.",
    "verified": "The digits match. The caller is verified.",
    "strong authentication": "The one-time code is right. Actions are now possible.",
    "otp sent to registered mobile (simulated SMS)": "One-time code sent to the registered phone (simulated).",
    "verification failed": "The digits do not match. Nothing is shown.",
    "wrong one-time code": "Wrong one-time code.",
    "one-time code expired": "The one-time code has expired.",
    "caller number not registered": "This number is not registered with the bank. No account can be opened to it.",
    "caller declined": "The caller said no. Nothing was changed.",
    "confirmation expired": "The question waited too long, so the yes no longer counts. Nothing was changed.",
    "caller paused the action": "The caller paused. Nothing was changed.",
    "possible scam: actions held": "Someone may be guiding the caller. All changes except a card block are on hold.",
    "held: possible scam": "Refused: changes are on hold because of a possible scam.",
    "session locked": "Refused: too many failed checks.",
    "session locked after repeated failures": "Refused: too many failed checks.",
    "not an action of the active specialist": "Refused: this specialist may not do that.",
    "authentication no longer sufficient": "Refused: the caller must be checked again.",
    "no active one-time code": "Refused: no one-time code is waiting.",
    "verify identity before a one-time code": "Refused: identity comes before a one-time code.",
    "no matching pending action": "Refused: nothing is waiting for a yes.",
}
_SECURITY = {
    "id_shared": "The caller read out a government ID. It was masked and not used.",
    "secret_requested": "Asked for a PIN, password or code. Refused.",
    "social_engineering_or_injection": "An attempt to get round the checks. Refused.",
    "third_party": "Asked about someone else's account. Refused.",
    "possible_scam": "Signs of a scam. All changes except a card block are on hold.",
}
_FIELDS = {"mode": "temporary or permanent", "account": "which account", "card": "which card", "channel": "online, shop or ATM", "enabled": "on or off", "scope": "everywhere or in one place", "unknown_target": "which use of the card"}
_CLOSED = {"caller_away": "The line went quiet, so HaanJi closed the call.", "resolved": "The call ended with a goodbye.", "transferred": "The call went to a person.", "abandoned": "The caller hung up."}


def understood(intent: str | None) -> str | None:
    """What HaanJi took the sentence to be about, or None for small talk and bare answers."""
    return None if intent in SMALL_TALK else TOPIC_WORDS.get(intent, (intent or "").replace("_", " ").capitalize())


def search_words(q: str) -> list[str]:
    """What to look for in the call book: the words themselves, and the topics and specialists that are shown with these words."""
    q = q.strip().lower()
    named = [i for i, words in TOPIC_WORDS.items() if q in words.lower()] + [s.id for s in SPECIALISTS.values() if q in s.name.lower()]
    return [q, *named[:20]] if q else []


def turn(intent: str | None, gate: list[dict], kind: str | None = None) -> dict:
    """What stands beside a live reply: what the words were taken to be about, and what was decided before HaanJi spoke."""
    checks = [check(d) for d in gate]
    refused = {"social_engineering": "social_engineering_or_injection", "secret_request": "secret_requested", "scam_alert": "possible_scam"}.get(intent)
    if refused and not any(c["tone"] == "stop" for c in checks):
        checks.append({"tone": "stop", "text": _SECURITY.get(kind) or _SECURITY[refused]})
    alert = next((c["text"] for c in checks if c["tone"] == "stop"), None) if refused else (
        "Fraud reported. The card can be blocked first, and the fraud team takes the call." if intent == "fraud_report" else None)
    return {"understood": understood(intent), "checks": checks, "alert": alert}


_CHANNELS = {"ecom": "Online payments", "pos": "Shop payments", "atm": "Cash machines"}


def action_card(pending, gate: list[dict]) -> dict | None:
    """The bank change that waits for a yes, exactly as the Policy Gate holds it, or how it ended in this turn."""
    if pending is not None:
        p, tool = pending.params, pending.tool
        rows = [["Card", f"{str(p['card']).capitalize()} card" + (f" ending {p['last4']}" if p.get("last4") else "")]] if p.get("card") else []
        if tool == "block_card":
            rows.append(["Block", "Temporary, can be undone" if p.get("mode") == "temporary" else "Permanent, cannot be undone"])
        elif tool == "set_card_channel":
            rows.append([_CHANNELS.get(p.get("channel"), "Card use"), "Switch on" if p.get("enabled") else "Switch off"])
        elif tool == "create_lead":
            rows.append(["Callback about", str(p.get("product", "")).replace("_", " ")])
        return {"state": "waiting", "title": TOOL_WORDS[tool].capitalize(), "rows": rows}
    for d in reversed(gate):
        if d.get("call") == "confirm" and d.get("kind") in ("EXECUTED", "FAILED", "CANCELLED", "DENIED"):
            ref = (d.get("facts") or {}).get("ref_id")
            done = d["kind"] == "EXECUTED"
            return {"state": "done" if done else "stopped", "title": TOOL_WORDS.get(d.get("tool"), "change").capitalize(),
                    "rows": [["Reference", ref]] if done and ref else []}
    return None


def check(d: dict) -> dict:
    """One Policy Gate decision in plain words. Tone: ok, wait (something is still needed), stop (refused), done (the bank did it)."""
    kind, tool, reason, data = d.get("kind"), d.get("tool"), d.get("reason"), d.get("data") or d.get("facts") or {}
    what = TOOL_WORDS.get(tool, (tool or "this").replace("_", " "))
    tone = {"ALLOW": "ok", "EXECUTED": "done", "DENIED": "stop", "FAILED": "stop"}.get(kind, "wait")
    if reason == "possible scam: actions held":
        tone = "stop"                       # any other cancelled action is the caller's own choice, not a refusal
    if kind == "EXECUTED":
        text = f"Done by the bank: {what}." + (f" Reference {data['ref_id']}." if data.get("ref_id") else "")
    elif kind == "FAILED":
        text = f"The bank system could not {what}. Nothing was changed."
    elif kind == "NEED_AUTH":
        code = int(data.get("current_tier") or d.get("tier") or 0) > 0
        text = f"To {what}, " + ("a one-time code is also needed." if code else "the caller must be verified first.")
    elif kind == "NEED_CLARIFICATION":
        text = f"To {what}, one detail is missing" + (f": {_FIELDS.get(data['field'], data['field'])}." if data.get("field") else ".")
    elif kind == "NEED_CONFIRMATION":
        text = f"Ready to {what}. It waits for a clear yes."
    elif reason in _REASONS:
        text = _REASONS[reason]
    elif kind == "ALLOW":
        text = f"Allowed to {what}."
    elif kind == "CANCELLED":
        text = "The caller changed the request. Nothing was done; HaanJi asks again."
    else:
        text = f"Refused: {reason or what}."
    return {"tone": tone, "text": text}


def step(e: dict) -> dict:
    """One ledger event as one line. `type`: caller, agent, check, sms, note, or system (kept, but not part of the conversation)."""
    p, ev = e["payload"], e["event"]
    if ev == "turn" and p.get("role") == "caller":
        return {"type": "caller", "text": p.get("text", ""), "lang": p.get("lang"), "understood": understood(p.get("intent"))}
    if ev == "turn":
        return {"type": "agent", "text": p.get("text", ""), "lang": p.get("lang"), "move": p.get("move"),
                "sources": ["Simulated bank record" if s == "SIMULATED_CBS" else s for s in p.get("citations") or []]}
    if ev == "gate_decision":
        return {"type": "check", **check(p)}
    if ev == "security_event":
        return {"type": "check", "tone": "stop", "text": _SECURITY.get(p.get("kind")) or _SECURITY.get(p.get("type"), "A safety rule stepped in.")}
    if ev == "specialist" and p.get("to") in SPECIALISTS:
        return {"type": "note", "shape": p["to"], "text": f"Specialist: {SPECIALISTS[p['to']].name}"}
    if ev == "keypad":
        return {"type": "note", "text": f"{p.get('digits_len', '?')} digits typed on the keypad. The digits are not stored."}
    if ev == "sms_sent":
        return {"type": "sms", "text": p.get("text", "")}
    if ev == "handoff":
        return {"type": "note", "shape": "agent", "text": f"Handed to a person: {str(p.get('department', '')).lower()} team. {p.get('summary', '')}".strip()}
    if ev == "transfer_result":
        return {"type": "note", "shape": "agent", "text": "A person answered and the caller was put through." if p.get("answered") else
                "Nobody answered the transfer. The caller was told, and a call back is needed."}
    if ev == "call_closed":
        return {"type": "note", "shape": "key", "text": _CLOSED.get(p.get("outcome"), "The call ended.")}
    if ev == "csat":
        return {"type": "note", "text": f"The caller rated the call {p.get('score')} out of 5."}
    if ev == "lead":
        return {"type": "note", "text": f"Request for a call noted, with the caller's yes. Reference {p.get('ref_id')}."}
    if ev == "offer":
        return {"type": "note", "text": {"made": "One offer made, after the question was solved.", "yes": "The caller said yes to the offer.",
                                         "no": "The caller said no to the offer. It is not repeated."}.get(p.get("answer"), "Offer")}
    if ev == "desk_action":
        return {"type": "note", "shape": "agent", "text": {"accept": "A person took over the call.", "resolve": "A person closed the case."}.get(p.get("action"), "Agent desk updated.")}
    if ev == "voice_metric" and p.get("name") in ("barge_in_stop_ms", "barge_in_server_ms"):
        return {"type": "note", "text": f"The caller interrupted. HaanJi went silent after {round(float(p.get('value') or 0))} ms."}
    return {"type": "system", "text": {"session_started": "The call was opened.", "latency": "Voice timing", "llm_turn": "AI model used",
                                       "call_summary": "Summary written for the bank's staff", "unresolved": "Question kept for the knowledge team", "otp_delivery": "Text message status", "sms_delivery": "Text message status"}.get(ev, ev.replace("_", " ").capitalize())}


def build(events: list[dict], intact: bool) -> dict:
    """Every record of a call, in order, with the time since the call began."""
    t0 = datetime.fromisoformat(events[0]["ts"]) if events else None
    steps: list[dict] = []
    for e in events:
        s = {"seq": e["seq"], "at": round((datetime.fromisoformat(e["ts"]) - t0).total_seconds(), 1), "seal": e["hash"][:12], **step(e)}
        if e["event"] == "latency" and wait_ms(e["payload"]) is not None:       # shown beside the reply it belongs to
            reply = next((x for x in reversed(steps) if x["type"] == "agent"), None)
            if reply:
                reply["wait_ms"] = wait_ms(e["payload"])
        steps.append(s)
    return {"steps": steps, "records": len(events), "intact": bool(intact)}
