"""Which hosted models are out of quota right now, shared by every call on this server.

A free tier answers 429 with "retry-after". Until then nobody asks that model again: each refused request would only
cost the caller time."""
from __future__ import annotations

import time

_until: dict[tuple[str, str], float] = {}
MAX_REST_S = 900.0
DEFAULT_REST_S = 5.0


def rest(base: str, model: str, retry_after: str | None) -> float:
    """Remember a 429. Returns how long the model rests, in seconds."""
    try:
        s = min(max(float(retry_after), 0.0), MAX_REST_S)
    except (TypeError, ValueError):
        s = DEFAULT_REST_S
    _until[(base, model)] = time.monotonic() + s
    return s


def refused(base: str, model: str, status: int, retry_after: str | None = None) -> None:
    """Remember why a service said no: 429 for as long as it asks, no credit or a bad key (402, 401, 403) for five minutes."""
    if status == 429:
        rest(base, model, retry_after)
    elif status in (401, 402, 403):
        rest(base, model, "300")


def resting(base: str, model: str) -> bool:
    return _until.get((base, model), 0.0) > time.monotonic()


def clear() -> None:
    _until.clear()
