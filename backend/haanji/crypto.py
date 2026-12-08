"""Keys and authenticated encryption for data HaanJi keeps (call state, the ledger at rest).

One root secret, separate keys per purpose (HMAC-SHA256 key derivation), so a key used for
one thing can never decrypt another. The root comes from HAANJI_STATE_KEY, else from the
server's Sarvam or LLM key (secret and already configured in production). With none set
(tests, a laptop without keys) there is no stable key: callers decide what that means
(call state uses a per-process key; the ledger stores redacted plaintext and reports it).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_ROOT_VARS = ("HAANJI_STATE_KEY", "SARVAM_API_KEY", "LLM_API_KEY", "GROQ_API_KEY")


class DecryptError(Exception):
    pass


def root_secret() -> bytes | None:
    for name in _ROOT_VARS:
        v = os.environ.get(name)
        if v:
            return v.encode()
    return None


def derive(purpose: str) -> bytes | None:
    root = root_secret()
    if root is None:
        return None
    # the state key keeps its original derivation, so calls in progress survive an upgrade
    label = b"haanji-call-state-v1" if purpose == "call-state" else f"haanji-{purpose}-v1".encode()
    if purpose == "call-state" and os.environ.get("HAANJI_STATE_KEY"):
        return hashlib.sha256(os.environ["HAANJI_STATE_KEY"].encode()).digest()
    return hmac.new(root, label, hashlib.sha256).digest()


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def seal(key: bytes, plaintext: bytes, aad: bytes) -> str:
    nonce = secrets.token_bytes(12)
    return f"{b64(nonce)}.{b64(AESGCM(key).encrypt(nonce, plaintext, aad))}"


def open_sealed(key: bytes, token: str, aad: bytes) -> bytes:
    try:
        nonce_s, body_s = token.split(".")
        return AESGCM(key).decrypt(unb64(nonce_s), unb64(body_s), aad)
    except (ValueError, InvalidTag) as err:
        raise DecryptError("could not decrypt") from err
