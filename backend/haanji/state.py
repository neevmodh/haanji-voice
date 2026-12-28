"""Carry a call between stateless servers (serverless hosting such as Vercel).

After every turn the server returns a snapshot of the call: the dialogue engine, its Policy
Gate session and the caller's simulated bank record, pickled, compressed and signed with
encrypted with AES-256-GCM. The browser sends it back with the next turn, so any server
instance can continue the call. The browser cannot read it (no customer data before
verification, no one-time-code material) and cannot change it (tier, consent, balances): a
snapshot is only unpickled after GCM authentication succeeds.

The signing key comes from HAANJI_STATE_KEY, else it is derived from the server's Sarvam or
LLM key (both secret, both already set in production), else it is random per process (local
development, where the in-memory call table is enough anyway).
"""
from __future__ import annotations

import copy
import io
import pickle
import secrets
import time
import zlib

from haanji.bank_sim import CallBank
from haanji.crypto import DecryptError, derive, open_sealed, seal

MAX_AGE_S = 2 * 60 * 60
MAX_TOKEN = 60_000
_PROCESS_KEY = secrets.token_bytes(32)


class StateError(Exception):
    pass


def _key() -> bytes:
    return derive("call-state") or _PROCESS_KEY




class _Pickler(pickle.Pickler):
    """Shared, per-server objects are written as names, not data."""

    def __init__(self, f, rt):
        super().__init__(f, protocol=pickle.HIGHEST_PROTOCOL)
        self.rt = rt

    def persistent_id(self, obj):
        rt = self.rt
        if obj is rt.bank or isinstance(obj, CallBank):
            return "bank"
        if obj is rt.kb:
            return "kb"
        if obj is rt.ledger:
            return "ledger"
        if type(obj).__name__ in ("Lockouts", "SharedLockouts"):
            return "lockouts"
        # The code must go to the inbox of the server that takes the next turn. Saved by value, this method would carry
        # a copy of the old server along, and the code would land in an inbox nobody reads.
        if callable(obj) and getattr(obj, "__name__", "") in ("<lambda>", "_deliver_otp"):
            return "otp_delivery"
        if callable(obj) and getattr(obj, "__name__", "") == "_deliver_sms":
            return "sms_delivery"
        if obj is rt:
            raise pickle.PicklingError("the server itself is never part of a saved call")
        if type(obj).__name__ in ("FallbackChain", "LlmUnderstanding", "Samajh"):
            return "llm"
        if type(obj).__name__ == "Phraser":
            return "phraser"
        if type(obj).__name__ == "Chat":
            return "chat"
        if type(obj).__name__ == "CardSelector":
            return "selector"
        if type(obj).__name__ == "Translator":
            return "translator"
        return None


class _Unpickler(pickle.Unpickler):
    def __init__(self, f, rt):
        super().__init__(f)
        self.rt = rt
        self.bank = CallBank(rt.bank)      # a restored call works on its own records, never on the shared ones

    def persistent_load(self, pid):
        rt = self.rt
        if pid == "bank":
            return self.bank
        if pid == "kb":
            return rt.kb
        if pid == "ledger":
            return rt.ledger
        if pid == "lockouts":
            return rt.lockouts
        if pid == "otp_delivery":
            return rt._deliver_otp
        if pid == "sms_delivery":
            return rt._deliver_sms
        if pid == "llm":
            from haanji.dialogue.fallback import build
            return build()
        if pid == "chat":
            from haanji.dialogue.chat import Chat
            chat = Chat()
            return chat if chat.enabled else None      # switched off since this call was saved: off for it too
        if pid == "selector":
            from haanji.kb.select import CardSelector
            return CardSelector()
        if pid == "translator":
            from haanji.lang.translate import shared
            return shared()
        if pid == "phraser":
            from haanji.dialogue.phrasing import Phraser
            return Phraser()
        raise pickle.UnpicklingError(f"unknown shared object {pid!r}")


def dump(rt, engine, extra: dict | None = None) -> str:
    s = engine.s
    cif = s.cif or s.candidate_cif
    payload = {
        "t": time.time(),
        "call_id": s.call_id,
        "customer": copy.deepcopy(engine.gate._bank.customer(cif)) if cif else None,
        "sms": rt.sms_outbox.get(s.call_id),
        "extra": extra or {},
    }
    buf = io.BytesIO()
    _Pickler(buf, rt).dump((payload, engine))
    return seal(_key(), zlib.compress(buf.getvalue(), 9), s.call_id.encode())


def load(rt, token: str, call_id: str):
    """Verify and restore a call. Returns (engine, extra). Raises StateError."""
    if not token or len(token) > MAX_TOKEN or token.count(".") != 1:
        raise StateError("bad call state")
    try:
        body = open_sealed(_key(), token, call_id.encode())
    except DecryptError as err:
        raise StateError("call state failed authentication") from err
    # authenticated: this is data a HaanJi server wrote itself, for this call
    unpickler = _Unpickler(io.BytesIO(zlib.decompress(body)), rt)
    payload, engine = unpickler.load()
    if payload["call_id"] != call_id:
        raise StateError("call state is for another call")
    if time.time() - payload["t"] > MAX_AGE_S:
        raise StateError("call state expired")
    cust = payload["customer"]
    if cust:
        unpickler.bank._customers[cust["cif_id"]] = cust
    if payload["sms"]:
        rt.sms_outbox[call_id] = payload["sms"]
    return engine, payload["extra"]
