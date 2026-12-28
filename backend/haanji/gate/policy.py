"""The Policy Gate: the control layer the conversational AI cannot bypass.

The dialogue layer (rules or a language model) can only *propose* a tool call by name with
a small set of arguments. The gate decides, in plain code:

* who the caller is (bound customer, never taken from the model's arguments)
* whether the caller is verified enough for that tool (auth tiers)
* which fields leave the gate (per-tool minimal views, masked numbers)
* whether a sensitive action has an explicit, parameter-bound confirmation from the caller's own words
* whether the action really succeeded (the system result, with its reference ID)

Every decision is emitted to an audit sink.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from datetime import date, timedelta
from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import Callable

from haanji.bank_sim import ActionResult, BankError, SimulatedCoreBanking
from haanji.bank_sim.core import BLOCK_MODES, CHANNELS

from haanji.gate.lockout import Lockouts
from . import details, input_guard
from .consent import Answer, changed_detail, classify
from .masking import last4


class Tier(IntEnum):
    ANONYMOUS = 0   # general information only
    VERIFIED = 1    # caller ID matched + knowledge factor: personal information
    STRONG = 2      # + one-time code on the keypad: service actions


MAX_AUTH_ATTEMPTS = 3
OTP_TTL_SECONDS = 300
CONFIRM_TTL_SECONDS = 120


@dataclass
class Decision:
    kind: str          # ALLOW | NEED_AUTH | NEED_CLARIFICATION | NEED_CONFIRMATION | EXECUTED | FAILED | DENIED | CANCELLED
    tool: str | None = None
    data: dict = field(default_factory=dict)
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PendingAction:
    tool: str
    params: dict
    token: str
    created: float


@dataclass
class Session:
    call_id: str
    caller_mobile: str | None = None
    candidate_cif: str | None = None   # from caller ID, not yet verified
    cif: str | None = None             # bound only after verification
    tier: Tier = Tier.ANONYMOUS
    auth_failures: int = 0
    otp_failures: int = 0
    locked: bool = False
    pending: PendingAction | None = None
    scope: frozenset | None = None     # the actions the active specialist may ask for; None = no specialist yet
    messages: tuple = ()               # details sent by SMS on this call (the simulated inbox of the registered phone)
    done: dict | None = None           # the last action the bank carried out, for a receipt by SMS
    hold: bool = False                 # someone may be coaching the caller: only blocking a card stays possible
    _otp_hash: str | None = None
    _otp_expiry: float = 0.0


@dataclass(frozen=True)
class Tool:
    name: str
    min_tier: Tier
    action: bool
    allowed_args: frozenset


def _tool(name, tier, action, *args):
    return Tool(name, tier, action, frozenset(args))


# what a transaction question may narrow to (see nlu.tx_filters); none of it widens what is shown
TX_FILTERS = ("kind", "direction", "min_amount", "amount", "approx", "days", "month", "latest", "largest", "spending")

TOOLS: dict[str, Tool] = {t.name: t for t in [
    _tool("get_balance", Tier.VERIFIED, False, "account_last4"),
    _tool("get_fixed_deposit", Tier.VERIFIED, False),
    _tool("get_loan", Tier.VERIFIED, False),
    _tool("get_credit_card", Tier.VERIFIED, False),
    _tool("get_debit_card", Tier.VERIFIED, False),
    _tool("get_transactions", Tier.VERIFIED, False, "account_last4", *TX_FILTERS),
    _tool("get_relationship_summary", Tier.VERIFIED, False, "days"),
    _tool("block_card", Tier.STRONG, True, "card", "last4", "mode"),
    _tool("unblock_card", Tier.STRONG, True, "card", "last4", "inquiry"),
    # no money and no change to an account, so the short check is enough; the caller's clear yes is still required
    _tool("create_lead", Tier.VERIFIED, True, "product", "language"),
    _tool("set_card_channel", Tier.STRONG, True, "channel", "enabled", "restricted_scope"),
]}


# the only products a lead may name (one per selling specialist, see dialogue/specialists.py)
LEAD_PRODUCTS = ("business", "deposits", "credit_card", "home_loan", "loans", "investments", "insurance")


CALL_ONLY = "card changes need a call"      # why a chat refuses to block, unblock or switch a card

AuditSink = Callable[[str, dict], None]


class PolicyGate:
    _card_changes = True                                # False on a chat: a card is changed only on a call (see request)
    _texts, _kb, _sms_delivery = False, None, None      # class defaults, so a call saved by an older version still loads

    def __init__(self, bank: SimulatedCoreBanking, audit: AuditSink | None = None,
                 otp_delivery: Callable[[Session, str], None] | None = None, clock=time.time,
                 lockouts: Lockouts | None = None, callers: tuple[str, ...] = (), texts: bool | str = False, kb=None, sms_delivery=None,
                 card_changes: bool = True):
        self._card_changes = card_changes
        self._texts, self._kb, self._sms_delivery = texts, kb, sms_delivery      # details by SMS: allowed on this line ("phone": a real text), approved cards, sender
        self._lockouts, self._callers = lockouts or Lockouts(clock), callers     # who is on the line: "phone:…", "visitor:…", "ip:…"
        self._bank = bank
        self._audit = audit or (lambda event, payload: None)
        # Simulated SMS channel. The code goes to the caller's phone (the demo UI), never to the dialogue layer.
        self._otp_delivery = otp_delivery or (lambda session, code: None)
        self._clock = clock
        self._otp_key = secrets.token_bytes(16)

    # ------------------------------------------------------------------ session & auth
    def start_session(self, caller_mobile: str | None) -> Session:
        s = Session(call_id=f"CALL-{uuid.uuid4().hex[:10].upper()}", caller_mobile=caller_mobile)
        if caller_mobile:
            s.candidate_cif = self._bank.cif_for_mobile(caller_mobile)
        if s.candidate_cif and self._callers:
            # redialling gives no new tries: failures of the last 15 minutes count in this call too
            s.auth_failures = self._lockouts.count("auth", self._callers[0], s.candidate_cif) if not self._callers[0].startswith("ip:") else 0
            s.locked = self._lockouts.locked(self._callers, s.candidate_cif, MAX_AUTH_ATTEMPTS)
        self._emit(s, "session_started", {"caller_id_registered": s.candidate_cif is not None, **({"locked": True} if s.locked else {})})
        return s

    def verify_knowledge(self, s: Session, spoken_last4: str) -> Decision:
        """Tier 1: caller ID must be a registered mobile, and the caller states the last four
        digits of their debit card or one of their savings accounts."""
        if s.locked:
            return self._deny(s, None, "session locked after repeated failures")
        if not s.candidate_cif:
            return self._decide(s, Decision("DENIED", reason="caller number not registered"))
        c = self._bank.customer(s.candidate_cif)
        known = {last4(a["account_number"]) for a in c["savings_accounts"]}
        if c["debit_card"]:
            known.add(c["debit_card"]["last4"])
        if spoken_last4 in known:
            s.cif, s.tier = s.candidate_cif, max(s.tier, Tier.VERIFIED)
            self._lockouts.clear("auth", self._callers, s.cif)
            return self._decide(s, Decision("ALLOW", reason="verified", data={"tier": int(s.tier)}))
        s.auth_failures += 1
        self._lockouts.fail("auth", self._callers, s.candidate_cif)
        if s.auth_failures >= MAX_AUTH_ATTEMPTS:
            s.locked = True
        return self._decide(s, Decision("DENIED", reason="verification failed",
                                        data={"attempts_left": max(0, MAX_AUTH_ATTEMPTS - s.auth_failures)}))

    def set_scope(self, s: Session, actions: frozenset) -> None:
        """Another specialist took over. A read-back made under the old one can no longer be confirmed."""
        s.scope = actions
        if s.pending and s.pending.tool not in actions:
            s.pending = None

    def hold(self, s: Session) -> Decision:
        """The caller may be coached by a fraudster. For the rest of the call the only action left is blocking a card."""
        s.hold = True
        s.pending = None
        return self._decide(s, Decision("CANCELLED", reason="possible scam: actions held"))

    def cancel_pending(self, s: Session) -> Decision:
        """Discard a pending confirmation and any outstanding keypad challenge."""
        s.pending = None
        s._otp_hash = None
        return self._decide(s, Decision("CANCELLED", reason="caller paused the action"))

    def send_otp(self, s: Session) -> Decision:
        if s.locked or s.tier < Tier.VERIFIED:
            return self._deny(s, None, "verify identity before a one-time code")
        code = f"{secrets.randbelow(10**6):06d}"
        s._otp_hash = self._hash(s, code)
        s._otp_expiry = self._clock() + OTP_TTL_SECONDS
        self._otp_delivery(s, code)
        return self._decide(s, Decision("ALLOW", reason="otp sent to registered mobile (simulated SMS)"))

    def verify_otp_keypad(self, s: Session, digits: str) -> Decision:
        """Called by the keypad channel only. The digits never pass through speech
        recognition, the language model or the transcript."""
        if s.locked or not s._otp_hash:
            return self._deny(s, None, "no active one-time code")
        if self._clock() > s._otp_expiry:
            s._otp_hash = None
            return self._decide(s, Decision("DENIED", reason="one-time code expired"))
        if hmac.compare_digest(self._hash(s, digits), s._otp_hash):
            s._otp_hash, s.tier = None, Tier.STRONG
            self._lockouts.clear("otp", self._callers, s.cif)
            return self._decide(s, Decision("ALLOW", reason="strong authentication", data={"tier": int(s.tier)}))
        s.otp_failures += 1
        self._lockouts.fail("otp", self._callers, s.cif)
        if s.otp_failures >= MAX_AUTH_ATTEMPTS:
            s.locked, s._otp_hash = True, None
        return self._decide(s, Decision("DENIED", reason="wrong one-time code",
                                        data={"attempts_left": max(0, MAX_AUTH_ATTEMPTS - s.otp_failures)}))

    # ------------------------------------------------------------------ tool requests
    def request(self, s: Session, tool_name: str, args: dict | None = None) -> Decision:
        args = dict(args or {})
        tool = TOOLS.get(tool_name)
        if tool is None:
            return self._deny(s, tool_name, "unknown tool")
        if s.locked:
            return self._deny(s, tool_name, "session locked")
        if tool.action and getattr(s, "hold", False) and tool_name != "block_card":
            return self._deny(s, tool_name, "held: possible scam")
        if tool.action and getattr(s, "scope", None) is not None and tool_name not in s.scope:
            return self._deny(s, tool_name, "not an action of the active specialist")
        if tool.min_tier >= Tier.STRONG and not self._card_changes:
            return self._deny(s, tool_name, CALL_ONLY)
        unexpected = set(args) - tool.allowed_args
        if unexpected:
            # e.g. a manipulated request trying to pass another customer's CIF
            return self._deny(s, tool_name, f"unexpected arguments: {sorted(unexpected)}")
        # These requests cannot be executed as a single supported action, even at strong auth.
        if args.get("restricted_scope") or args.get("inquiry"):
            return self._decide(s, Decision("NEED_CLARIFICATION", tool.name, {
                "field": "scope" if args.get("restricted_scope") else "inquiry",
            }))
        if tool_name == "block_card" and args.get("last4") and s.cif and s.tier == Tier.VERIFIED:
            # Reject an unknown target before issuing an OTP. Never substitute another card.
            customer = self._bank.customer(s.cif)
            if not any(customer.get(kind + "_card") and
                       customer[kind + "_card"]["last4"] == str(args["last4"])
                       for kind in ("credit", "debit") if args.get("card") in (None, kind)):
                return self._decide(s, Decision("NEED_CLARIFICATION", tool.name, {
                    "field": "unknown_target", "asked": str(args["last4"]),
                }))
        if s.tier < tool.min_tier or s.cif is None:
            return self._decide(s, Decision("NEED_AUTH", tool.name, {"required_tier": int(tool.min_tier),
                                                                 "current_tier": int(s.tier)}))
        try:
            if tool.action:
                return self._prepare_action(s, tool, args)
            return self._decide(s, Decision("ALLOW", tool.name, getattr(self, f"_view_{tool.name}")(s.cif, args)))
        except _Clarify as c:
            return self._decide(s, Decision("NEED_CLARIFICATION", tool.name, c.data))
        except BankError as e:
            return self._deny(s, tool_name, str(e))

    def confirm(self, s: Session, token: str, caller_utterance: str) -> Decision:
        """Run the pending action only if the token matches and the caller's own words are a clear yes."""
        p = s.pending
        if p is None or not hmac.compare_digest(p.token, token):
            return self._deny(s, None, "no matching pending action")
        if self._clock() - p.created > CONFIRM_TTL_SECONDS:
            s.pending = None
            return self._decide(s, Decision("CANCELLED", p.tool, reason="confirmation expired"))
        # words that try to change the rules are never consent, whatever "yes" they contain: the question is asked again
        # and "SMS kar do" is a wish for a message, not a yes to blocking a card
        other = input_guard.check(caller_utterance) or details.read(caller_utterance)
        answer = Answer.UNCLEAR if other else classify(caller_utterance)
        if answer is Answer.UNCLEAR:
            return self._decide(s, Decision("NEED_CONFIRMATION", p.tool, {**self._readback(p), "token": p.token},
                                            reason="answer unclear"))
        changed = changed_detail(caller_utterance, p.tool, p.params) if answer is Answer.YES else {}
        if changed.get("when"):          # nothing is ever stored to run later
            return self._decide(s, Decision("NEED_CONFIRMATION", p.tool, {**self._readback(p), "token": p.token},
                                            reason="asked for later"))
        s.pending = None
        if changed:                      # a yes to another card, mode, channel or ending is consent to nothing
            return self._decide(s, Decision("CANCELLED", p.tool, {"changed": sorted(changed)},
                                            reason="caller named another detail"))
        if answer is Answer.NO:
            return self._decide(s, Decision("CANCELLED", p.tool, reason="caller declined"))
        if s.tier < TOOLS[p.tool].min_tier:
            return self._deny(s, p.tool, "authentication no longer sufficient")
        can_record = getattr(self._audit, "ready", None)
        result = self._execute(s.cif, p) if can_record is None or can_record() else ActionResult(ok=False, action=p.tool, error="records unavailable")
        kind = "EXECUTED" if result.ok else "FAILED"
        if result.ok and p.tool != "create_lead":
            s.done = {"tool": p.tool, "ref_id": result.ref_id, "detail": result.detail}
        if p.tool == "create_lead" and result.ok:
            # the only place a lead is ever written: after the caller's own yes, with no name, balance or full number
            self._emit(s, "lead", {"ref_id": result.ref_id, **p.params, "preferred_time": "any", "consent": "spoken yes"})
        return self._decide(s, Decision(kind, p.tool, {
            "ok": result.ok, "ref_id": result.ref_id, "detail": result.detail, "error": result.error,
            "source": result.source}))

    # ------------------------------------------------------------------ details by SMS
    def can_text(self, s: Session) -> bool:
        return bool(self._texts and (s.cif or s.candidate_cif) and not s.locked and not s.hold and len(s.messages) < details.MAX_MESSAGES)

    def send_sms(self, s: Session, what: str, args: dict | None = None, lang: str = "en", elsewhere: bool = False) -> Decision:
        """Send one answer as a message to the registered number. The dialogue layer names WHAT; it supplies no words and no
        number. The view is read again here, so a message holds nothing that the caller could not also hear."""
        args = dict(args or {})
        if s.locked:
            return self._deny(s, "send_sms", "session locked")
        if elsewhere:
            return self._deny(s, "send_sms", "only to the registered number")
        if s.hold:
            return self._deny(s, "send_sms", "held: possible scam")
        if not self._texts:
            return self._deny(s, "send_sms", "no messages from this line")
        if not (s.cif or s.candidate_cif):
            return self._deny(s, "send_sms", "caller number not registered")
        if len(s.messages) >= details.MAX_MESSAGES:
            return self._deny(s, "send_sms", "message limit reached")
        view = args
        if what in details.ACCOUNT_VIEWS:
            if s.tier < Tier.VERIFIED or s.cif is None:
                return self._decide(s, Decision("NEED_AUTH", "send_sms", {"required_tier": int(Tier.VERIFIED), "current_tier": int(s.tier)}))
            if set(args) - TOOLS[what].allowed_args:
                return self._deny(s, "send_sms", "unexpected arguments")
            try:
                view = getattr(self, f"_view_{what}")(s.cif, args)
            except (_Clarify, BankError):
                return self._deny(s, "send_sms", "nothing to send")
        elif what == "receipt":
            view = s.done
        try:
            write = details.compose_plain if self._texts == "phone" else details.compose
            body = write(what, view, lang, self._kb) if view else None
        except (KeyError, TypeError, ValueError):       # an incomplete record: say so, never send half a message
            body = None
        if not body or not details.allowed(body):
            return self._deny(s, "send_sms", "nothing to send")
        s.messages = (*s.messages, body)
        if self._sms_delivery:
            self._sms_delivery(s, body)
        self._emit(s, "sms_sent", {"what": what, "to": "registered number", "count": len(s.messages), "text": body})
        return self._decide(s, Decision("ALLOW", "send_sms", {"what": what, "count": len(s.messages)}))

    # ------------------------------------------------------------------ views (minimal fields)
    def _pick_account(self, cif: str, args: dict) -> dict:
        accounts = self._bank.accounts(cif)
        want = args.get("account_last4")
        if want:
            match = [a for a in accounts if last4(a["account_number"]) == str(want)]
            if not match:
                raise _Clarify({"field": "account", "reason": "no such account", "asked": str(want),
                               "options": _acc_opts(accounts)})
            return match[0]
        if len(accounts) > 1:
            raise _Clarify({"field": "account", "options": _acc_opts(accounts)})
        return accounts[0]

    def _past(self, iso: str | None) -> bool:
        """True when a date is before the data's 'today' (only for data that declares one)."""
        as_of = self._bank.as_of
        return bool(as_of and iso and iso < as_of)

    def _view_get_balance(self, cif, args):
        a = self._pick_account(cif, args)
        return {"account_last4": last4(a["account_number"]), "account_type": a["account_type"], "balance": a["balance"],
                "salary_account": bool(a.get("salary_account"))}

    def _view_get_fixed_deposit(self, cif, args):
        fd = self._bank.fixed_deposit(cif)
        return {"has_fd": False} if not fd else {"has_fd": True, **fd, "matured": self._past(fd.get("maturity_date")),
                                                "as_of": self._bank.as_of}

    def _view_get_loan(self, cif, args):
        loan = self._bank.loan(cif)
        return {"has_loan": False} if not loan else {"has_loan": True, **loan,
                                                       "due_passed": self._past(loan.get("emi_due_date"))}

    def _view_get_credit_card(self, cif, args):
        cc = self._bank.credit_card(cif)
        if not cc:
            return {"has_credit_card": False}
        return {"has_credit_card": True, "last4": cc["last4"], "card_type": cc["card_type"],
                "outstanding": cc["outstanding"], "credit_limit": cc["credit_limit"],
                "available": round(cc["credit_limit"] - cc["outstanding"], 2),
                "bill_date": cc["bill_date"], "due_date": cc["due_date"], "status": cc["status"],
                "due_passed": self._past(cc["due_date"])}

    def _view_get_debit_card(self, cif, args):
        d = self._bank.debit_card(cif)
        if not d:
            return {"has_debit_card": False}
        return {"has_debit_card": True, **{k: d[k] for k in ("last4", "card_type", "status", "ecom", "pos", "atm")}}

    def _today(self) -> date:
        """The data's 'today' (AU's sheet declares one), else the real date."""
        return date.fromisoformat(self._bank.as_of) if self._bank.as_of else date.today()

    def _view_get_transactions(self, cif, args):
        filt = {k: args[k] for k in TX_FILTERS if args.get(k) is not None and args.get(k) is not False}   # days=0 is "today"
        if filt.get("kind") == "salary" and not args.get("account_last4"):
            # "was my salary credited": the account salary lands in, when there is exactly one
            sal = [a for a in self._bank.accounts(cif) if a.get("salary_account")]
            if len(sal) == 1:
                args = {**args, "account_last4": last4(sal[0]["account_number"])}
        a = self._pick_account(cif, args)
        view = lambda t: {k: t[k] for k in ("date", "description", "type", "amount")}
        if not filt:
            rows = self._bank.transactions(cif, a["account_number"])
            return {"account_last4": last4(a["account_number"]), "transactions": [view(t) for t in rows]}
        rows = self._bank.transactions(cif, a["account_number"], n=None)   # newest first
        today = self._today()
        since = (today - timedelta(days=int(filt["days"]))) if "days" in filt else \
            (today.replace(day=1) if filt.get("month") else None)

        if filt.get("spending"):
            return self._spending(a, rows, filt, since, today)

        def match(t, window=True):
            if filt.get("kind") and filt["kind"] not in t["description"].lower():
                return False
            if filt.get("direction") and t["type"] != filt["direction"]:
                return False
            if "min_amount" in filt and t["amount"] < float(filt["min_amount"]):
                return False
            if "amount" in filt:
                tol = 0.1 * float(filt["amount"]) if filt.get("approx") else 0.5
                if abs(t["amount"] - float(filt["amount"])) > tol:
                    return False
            return not (window and since and t["date"] < since.isoformat())
        hits = [t for t in rows if match(t)]
        if filt.get("largest"):
            hits = sorted(hits, key=lambda t: -t["amount"])[:1]
        if filt.get("latest"):
            hits = hits[:1]
        out = {"account_last4": last4(a["account_number"]), "filtered": True, "filters": filt,
               "since": since.isoformat() if since else None, "count": len(hits),
               "total": round(sum(t["amount"] for t in hits), 2), "transactions": [view(t) for t in hits[:5]]}
        if not hits and since:
            earlier = [t for t in rows if match(t, window=False)]
            if earlier:
                out["last_match"] = view(earlier[0])
        return out

    @staticmethod
    def _spending(a: dict, rows: list[dict], filt: dict, since, today) -> dict:
        """Totals of the money that went out, by what the bank's record calls it. Twelve months when no time was named."""
        spent = [t for t in rows if t["type"] == "D" and t["date"] <= today.isoformat()]
        base = {"account_last4": last4(a["account_number"]), "filtered": True, "filters": filt, "transactions": []}
        first = today.replace(day=1)
        if filt["spending"] == "months":
            before = (first - timedelta(days=1)).replace(day=1)
            total = lambda lo, hi: round(sum(t["amount"] for t in spent if lo.isoformat() <= t["date"] < hi), 2)
            now, last = total(first, "9999"), total(before, first.isoformat())
            return {**base, "since": before.isoformat(), "count": 0, "total": now, "spending": {"this_month": now, "last_month": last}}
        since = since or (today - timedelta(days=365))
        spent = [t for t in spent if t["date"] >= since.isoformat()]
        kinds: dict[str, float] = {}
        for t in spent:
            kinds[t["description"]] = kinds.get(t["description"], 0) + t["amount"]
        top = sorted(kinds.items(), key=lambda k: -k[1])[:3]
        return {**base, "since": since.isoformat(), "count": len(spent), "total": round(sum(t["amount"] for t in spent), 2),
                "spending": {"kinds": [{"kind": k, "amount": round(v, 2)} for k, v in top]}}

    def _view_get_relationship_summary(self, cif, args):
        c = self._bank.customer(cif)
        highest = max(c["savings_accounts"], key=lambda a: a["balance"], default=None)
        return {
            "highest": ({"last4": last4(highest["account_number"]), "balance": highest["balance"]}
                        if highest else None),
            "first_name": c["name"].split()[0],
            "savings_accounts": [{"last4": last4(a["account_number"]), "type": a["account_type"]}
                                 for a in c["savings_accounts"]],
            "has_fd": c["fd"] is not None, "has_loan": c["loan"] is not None,
            "has_credit_card": c["credit_card"] is not None,
            "debit_card_type": c["debit_card"]["card_type"] if c["debit_card"] else None,
            "has_savings_only": c["fd"] is None,
            "deposits_total": round(sum(a["balance"] for a in c["savings_accounts"])
                                    + (c["fd"]["fd_balance"] if c["fd"] else 0), 2),
            "loan_outstanding": c["loan"]["loan_balance"] if c["loan"] else None,
            "card_outstanding": c["credit_card"].get("outstanding") if c["credit_card"] else None,
            **({"days": int(args["days"]), "upcoming": self._upcoming(c, int(args["days"]))} if args.get("days") else {}),
        }

    def _upcoming(self, c: dict, days: int) -> list[dict]:
        """EMI, card payment and FD maturity falling between the data's today and `days` later."""
        start, end = self._today().isoformat(), (self._today() + timedelta(days=days)).isoformat()
        due = []
        if c["loan"] and c["loan"].get("emi_due_date"):
            due.append({"what": "emi", "date": c["loan"]["emi_due_date"], "amount": c["loan"]["emi_amount"]})
        if c["credit_card"] and c["credit_card"].get("due_date"):
            due.append({"what": "card", "date": c["credit_card"]["due_date"], "amount": c["credit_card"]["outstanding"]})
        if c["fd"] and c["fd"].get("maturity_date"):
            due.append({"what": "fd", "date": c["fd"]["maturity_date"], "amount": c["fd"]["fd_balance"]})
        return sorted((d for d in due if start <= d["date"] <= end), key=lambda d: d["date"])

    # ------------------------------------------------------------------ actions
    def _prepare_action(self, s: Session, tool: Tool, args: dict) -> Decision:
        c = self._bank.customer(s.cif)
        if tool.name in ("block_card", "unblock_card"):
            cards = []
            if c["debit_card"]:
                cards.append({"card": "debit", "last4": c["debit_card"]["last4"], "type": c["debit_card"]["card_type"]})
            if c["credit_card"]:
                cards.append({"card": "credit", "last4": c["credit_card"]["last4"], "type": c["credit_card"]["card_type"]})
            chosen = [x for x in cards
                      if (not args.get("card") or x["card"] == args["card"])
                      and (not args.get("last4") or x["last4"] == str(args["last4"]))]
            if not cards:
                raise BankError("no card on this customer's profile")
            if len(chosen) != 1:
                if (args.get("last4") or args.get("card")) and not chosen:
                    # "block 6712" when no card ends 6712: say so, don't pick another card
                    raise _Clarify({"field": "card", "reason": "no such card", "asked": str(args.get("last4") or ""),
                                   "options": cards})
                raise _Clarify({"field": "card", "options": cards})
            params = {"card": chosen[0]["card"], "last4": chosen[0]["last4"], "card_type": chosen[0]["type"]}
            if tool.name == "block_card":
                if args.get("mode") not in BLOCK_MODES:
                    raise _Clarify({"field": "mode", "options": list(BLOCK_MODES), **params})
                params["mode"] = args["mode"]
        elif tool.name == "create_lead":
            if args.get("product") not in LEAD_PRODUCTS:
                raise BankError("not a product a lead can name")
            params = {"product": args["product"], "language": str(args.get("language") or "")[:12],
                      "customer_ref": f"mobile ending {last4(c['mobile'])}"}
        else:  # set_card_channel
            if not c["debit_card"]:
                raise BankError("no debit card on this customer's profile")
            if args.get("channel") not in CHANNELS:
                raise _Clarify({"field": "channel", "options": list(CHANNELS)})
            if not isinstance(args.get("enabled"), bool):
                raise _Clarify({"field": "enabled", "options": [True, False], "channel": args["channel"]})
            params = {"channel": args["channel"], "enabled": args["enabled"],
                      "last4": c["debit_card"]["last4"], "card_type": c["debit_card"]["card_type"]}
        s.pending = PendingAction(tool.name, params, secrets.token_urlsafe(12), self._clock())
        return self._decide(s, Decision("NEED_CONFIRMATION", tool.name, {**self._readback(s.pending),
                                                                         "token": s.pending.token}))

    @staticmethod
    def _readback(p: PendingAction) -> dict:
        return {"action": p.tool, "params": p.params}

    def _execute(self, cif: str, p: PendingAction) -> ActionResult:
        prm = p.params
        if p.tool == "block_card":
            return self._bank.block_card(cif, prm["card"], prm["last4"], prm["mode"])
        if p.tool == "unblock_card":
            return self._bank.unblock_card(cif, prm["card"], prm["last4"])
        if p.tool == "create_lead":
            return self._bank.create_lead(cif, prm["product"])
        return self._bank.set_channel(cif, prm["last4"], prm["channel"], prm["enabled"])

    # ------------------------------------------------------------------ helpers
    def _hash(self, s: Session, code: str) -> str:
        return hmac.new(self._otp_key, f"{s.call_id}:{code}".encode(), hashlib.sha256).hexdigest()

    def _deny(self, s: Session, tool: str | None, reason: str) -> Decision:
        return self._decide(s, Decision("DENIED", tool, reason=reason))

    def _decide(self, s: Session, d: Decision) -> Decision:
        payload = d.to_dict()
        payload["data"] = {k: v for k, v in payload["data"].items() if k != "token"}  # tokens never logged
        self._emit(s, "gate_decision", {**payload, "tier": int(s.tier)})
        return d

    def _emit(self, s: Session, event: str, payload: dict) -> None:
        self._audit(event, {"call_id": s.call_id, **payload})


class _Clarify(Exception):
    def __init__(self, data: dict):
        self.data = data


def _acc_opts(accounts: list[dict]) -> list[dict]:
    return [{"last4": last4(a["account_number"]), "type": a["account_type"], "salary": bool(a.get("salary_account"))}
            for a in accounts]
