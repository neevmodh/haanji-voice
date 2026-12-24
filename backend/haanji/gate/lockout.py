"""Failed identity checks that outlive one call, so hanging up and redialling does not give three new tries.

Counted per caller AND customer: a caller who fails is stopped for that customer only, and cannot lock the customer out
for anyone else. A second, higher limit per network address stops somebody who changes their caller id on every try.
Kept in memory: one server counts for itself, and nothing about the caller's address is written to the audit trail.
"""
from __future__ import annotations

import threading
import time

WINDOW_S = 15 * 60
LIMITS = {"ip": 12}          # everything else (a phone number, an open page): the same three as inside a call
MAX_KEYS = 20_000


class Lockouts:
    def __init__(self, clock=time.time):
        self._clock, self._lock = clock, threading.Lock()
        self._fails: dict[tuple[str, str, str], list[float]] = {}

    def _recent(self, key) -> list[float]:
        now = self._clock()
        return [t for t in self._fails.get(key, ()) if now - t < WINDOW_S]

    def count(self, kind: str, caller: str, cif: str) -> int:
        with self._lock:
            return len(self._recent((kind, caller, cif)))

    def fail(self, kind: str, callers: tuple[str, ...], cif: str) -> None:
        with self._lock:
            for caller in callers:
                key = (kind, caller, cif)
                self._fails[key] = self._recent(key) + [self._clock()]
            while len(self._fails) > MAX_KEYS:
                self._fails.pop(next(iter(self._fails)))

    def clear(self, kind: str, callers: tuple[str, ...], cif: str) -> None:
        """A passed check forgives this caller's own mistakes, never the count of the shared network address."""
        with self._lock:
            for caller in callers:
                if not caller.startswith("ip:"):
                    self._fails.pop((kind, caller, cif), None)

    def locked(self, callers: tuple[str, ...], cif: str, limit: int) -> bool:
        return any(self.count(kind, c, cif) >= LIMITS.get(c.split(":", 1)[0], limit) for kind in ("auth", "otp") for c in callers)
