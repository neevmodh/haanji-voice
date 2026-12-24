"""Shared HTTP clients. A call is rebuilt from its saved state on every request, and a new client each time costs about
20 ms of processor time (loading certificates) and a new connection to the provider. One client per timeout does it once."""
from __future__ import annotations

from functools import lru_cache

import httpx


@lru_cache(maxsize=16)
def http_client(timeout: float, connect: float, base_url: str = "") -> httpx.Client:
    """Safe to use from many threads; keeps connections open between calls. Never closed: it lives as long as the server."""
    return httpx.Client(base_url=base_url, timeout=httpx.Timeout(timeout, connect=connect),
                        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=60.0))
