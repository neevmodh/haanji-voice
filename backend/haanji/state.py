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

import base64
import copy
import hashlib
import hmac
import io
import os
import pickle
import secrets
import time
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAX_AGE_S = 2 * 60 * 60
MAX_TOKEN = 60_000
_PROCESS_KEY = secrets.token_bytes(32)


class StateError(Exception):
    pass


def _key() -> bytes:
    explicit = os.environ.get("HAANJI_STATE_KEY")
    if explicit:
        return hashlib.sha256(explicit.encode()).digest()
    for name in ("SARVAM_API_KEY", "LLM_API_KEY", "GROQ_API_KEY"):
        v = os.environ.get(name)
        if v:
            return hmac.new(v.encode(), b"haanji-call-state-v1", hashlib.sha256).digest()
    return _PROCESS_KEY


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class _Pickler(pickle.Pickler):
    """Shared, per-server objects are written as names, not data."""

    def __init__(self, f, rt):
        super().__init__(f, protocol=pickle.HIGHEST_PROTOCOL)
        self.rt = rt

    def persistent_id(self, obj):
        rt = self.rt
        if obj is rt.bank:
            return "bank"
        if obj is rt.kb:
            return "kb"
        if obj is rt.ledger:
            return "ledger"
        if callable(obj) and getattr(obj, "__name__", "") == "<lambda>":
            return "otp_delivery"
        if type(obj).__name__ == "LlmUnderstanding":
            return "llm"
        return None


class _Unpickler(pickle.Unpickler):
    def __init__(self, f, rt):
        super().__init__(f)
        self.rt = rt

    def persistent_load(self, pid):
        rt = self.rt
        if pid == "bank":
            return rt.bank
        if pid == "kb":
            return rt.kb
        if pid == "ledger":
            return rt.ledger
        if pid == "otp_delivery":
            return lambda s, code: rt.sms_outbox.__setitem__(s.call_id, code)
        if pid == "llm":
            from haanji.dialogue.llm_nlu import LlmUnderstanding
            return LlmUnderstanding()
        raise pickle.UnpicklingError(f"unknown shared object {pid!r}")


def dump(rt, engine, extra: dict | None = None) -> str:
    s = engine.s
    cif = s.cif or s.candidate_cif
    payload = {
        "t": time.time(),
        "call_id": s.call_id,
        "customer": copy.deepcopy(rt.bank._customers.get(cif)) if cif else None,
        "sms": rt.sms_outbox.get(s.call_id),
        "extra": extra or {},
    }
    buf = io.BytesIO()
    _Pickler(buf, rt).dump((payload, engine))
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(_key()).encrypt(nonce, zlib.compress(buf.getvalue(), 9), s.call_id.encode())
    return f"{_b64(nonce)}.{_b64(sealed)}"


def load(rt, token: str, call_id: str):
    """Verify and restore a call. Returns (engine, extra). Raises StateError."""
    if not token or len(token) > MAX_TOKEN or token.count(".") != 1:
        raise StateError("bad call state")
    nonce_s, sealed_s = token.split(".")
    try:
        body = AESGCM(_key()).decrypt(_unb64(nonce_s), _unb64(sealed_s), call_id.encode())
    except (ValueError, InvalidTag) as err:
        raise StateError("call state failed authentication") from err
    # authenticated: this is data a HaanJi server wrote itself, for this call
    payload, engine = _Unpickler(io.BytesIO(zlib.decompress(body)), rt).load()
    if payload["call_id"] != call_id:
        raise StateError("call state is for another call")
    if time.time() - payload["t"] > MAX_AGE_S:
        raise StateError("call state expired")
    cust = payload["customer"]
    if cust:
        rt.bank._customers[cust["cif_id"]] = cust
    if payload["sms"]:
        rt.sms_outbox[call_id] = payload["sms"]
    return engine, payload["extra"]
