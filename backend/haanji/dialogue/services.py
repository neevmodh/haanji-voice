"""What differs between the hosted model services HaanJi can use. Every one speaks the same chat format; OpenAI's reasoning
models name the length limit differently, take no temperature with reasoning on, and keep a request unless asked not to."""
from __future__ import annotations

import os

import httpx

from . import limits

OPENAI = "https://api.openai.com/v1"


def is_openai(base: str) -> bool:
    return "api.openai.com" in base


def key_for(prefix: str, base: str) -> str:
    """The service's own key, or OPENAI_API_KEY when the address is OpenAI's, so that the key is written down once."""
    return os.environ.get(f"{prefix}_API_KEY", "") or (os.environ.get("OPENAI_API_KEY", "") if is_openai(base) else "")


def fit(base: str, body: dict) -> dict:
    """The same request in the words this service accepts."""
    if not is_openai(base):
        return body
    body = {k: v for k, v in body.items() if k != "temperature"}
    if "max_tokens" in body:
        body["max_completion_tokens"] = body.pop("max_tokens")
    tier = {"service_tier": os.environ["OPENAI_SERVICE_TIER"]} if os.environ.get("OPENAI_SERVICE_TIER") else {}
    return {"reasoning_effort": "none", "store": False, **tier, **body}


def spare_key() -> str:
    """OpenAI's key when HAANJI_SPARE=openai: it then does Sarvam's small talk and listening while Sarvam cannot.
    Rewording a reply is left out: the approved sentence is ready, and OpenAI would add about a second."""
    return os.environ.get("OPENAI_API_KEY", "") if os.environ.get("HAANJI_SPARE") == "openai" else ""


def ask(client, url: str, key: str, body: dict, seconds: float | None = None) -> tuple[httpx.Response, str]:
    """Sarvam's answer and the model that gave it; OpenAI's while Sarvam is out of credit or quota."""
    timeout = {} if seconds is None else {"timeout": max(0.1, seconds)}
    spare, r = spare_key(), None
    if key and not (spare and limits.resting(url, body["model"])):
        r = client.post(url, headers={"api-subscription-key": key}, json=body, **timeout)
        limits.refused(url, body["model"], r.status_code, getattr(r, "headers", {}).get("retry-after"))
        if r.status_code == 200 or not spare:
            return r, body["model"]
    model = os.environ.get("OPENAI_SPARE_MODEL", "gpt-6-luna")
    return client.post(f"{OPENAI}/chat/completions", headers={"Authorization": f"Bearer {spare}"}, json=fit(OPENAI, {**body, "model": model}),
                       timeout=float(os.environ.get("OPENAI_SPARE_TIMEOUT_S", "2.0"))), model
