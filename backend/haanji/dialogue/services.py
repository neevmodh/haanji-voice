"""What differs between the hosted model services HaanJi can use. Every one speaks the same chat format; OpenAI's reasoning
models name the length limit differently, take no temperature with reasoning on, and keep a request unless asked not to."""
from __future__ import annotations

import os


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
    return {"reasoning_effort": "none", "store": False, **body}
