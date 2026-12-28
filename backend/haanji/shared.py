"""What several HaanJi servers must know together: calls in progress, failed identity checks and request counts.

Off unless HAANJI_SHARED_URL names a Valkey server (valkey:// or valkeys://). Then each server also keeps its own copy in
memory, so if Valkey stops the calls go on, one server at a time, and the log and the health check say so.

Nothing readable is kept there: a call is sealed with AES-256-GCM (state.py), the names of callers and customers are one-way
codes, and every entry expires by itself.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import logging
import os
import secrets
import time

from haanji.crypto import derive
from haanji.gate.lockout import WINDOW_S, Lockouts

log = logging.getLogger("haanji")
CALL_TTL_S = 30 * 60
LOCK_S = 8.0                 # a server that dies in the middle of a turn holds the call no longer than this
RETRY_S = 5.0                # after a failure, this long before Valkey is asked again
# one step on the server: forget old entries, count, and add this one only if there is room
_HIT = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1] - ARGV[2])
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) then return 0 end
redis.call('ZADD', KEYS[1], ARGV[1], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[2])
return 1
"""


class Shared:
    def __init__(self, url: str | None = None, client=None, clock=time.time):
        url = os.environ.get("HAANJI_SHARED_URL") if url is None else url
        self._clock, self._down_until, self.failures = clock, 0.0, 0
        self._secret = derive("shared-names") or secrets.token_bytes(32)
        self._db = client
        if url and client is None:
            import valkey                                      # only a server that uses it needs the package
            self._db = valkey.Valkey.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, health_check_interval=15)

    @property
    def on(self) -> bool:
        return self._db is not None

    @property
    def status(self) -> str:
        """Asked, not assumed: a store that was never reached must not read as fine."""
        return "off" if not self.on else "ok" if self._ask(lambda c: c.ping()) else "down"

    def _name(self, kind: str, *parts: str) -> str:
        return f"haanji:{kind}:" + hmac.new(self._secret, "\x1f".join(parts).encode(), hashlib.sha256).hexdigest()[:40]

    def _ask(self, fn, otherwise=None):
        """One question to Valkey. A failure never reaches the caller: the server's own memory answers instead."""
        if not self.on or self._clock() < self._down_until:
            return otherwise
        try:
            return fn(self._db)
        except Exception as err:             # noqa: BLE001 - down, slow or refused alike
            self.failures += 1
            self._down_until = self._clock() + RETRY_S
            log.error("ALARM shared store unavailable, this server goes on alone: %s: %s", type(err).__name__, str(err)[:160])
            return otherwise

    # ------------------------------------------------------------------ calls in progress
    def save_call(self, call_id: str, version: int, sealed: str) -> bool:
        return bool(self._ask(lambda c: c.set(self._name("call", call_id), f"{version}|{sealed}", ex=CALL_TTL_S)))

    def load_call(self, call_id: str) -> tuple[int, str] | None:
        raw = self._ask(lambda c: c.get(self._name("call", call_id)))
        if not raw:
            return None
        version, _, sealed = (raw.decode() if isinstance(raw, bytes) else raw).partition("|")
        return int(version), sealed

    @contextlib.contextmanager
    def turn(self, call_id: str):
        """One turn of a call at a time, whichever server takes it."""
        lock = self._ask(lambda c: c.lock(self._name("turn", call_id), timeout=LOCK_S, sleep=0.02, thread_local=False))
        held = bool(lock is not None and self._ask(lambda c: lock.acquire(blocking=True, blocking_timeout=LOCK_S + 1)))
        try:
            yield
        finally:
            if held:
                with contextlib.suppress(Exception):          # it ran out, or Valkey is gone: nothing to give back
                    lock.release()

    # ------------------------------------------------------------------ counts
    def hit(self, name: str, limit: int, window_s: int = 60) -> bool | None:
        """Count one request. True: allowed. False: over the limit. None: not known here, use this server's own count."""
        got = self._ask(lambda c: c.eval(_HIT, 1, self._name("hits", name), self._clock(), window_s, limit, secrets.token_hex(8)))
        return None if got is None else bool(got)


class SharedLockouts(Lockouts):
    """Failed identity checks counted across servers. Each server also counts its own, so losing Valkey never clears them."""

    def __init__(self, shared: Shared, clock=time.time):
        super().__init__(clock)
        self.shared = shared

    def count(self, kind: str, caller: str, cif: str) -> int:
        name = self.shared._name("fails", kind, caller, cif)
        everywhere = self.shared._ask(lambda c: c.zcount(name, self._clock() - WINDOW_S, "+inf"), 0)
        return max(int(everywhere), super().count(kind, caller, cif))

    def fail(self, kind: str, callers: tuple[str, ...], cif: str) -> None:
        super().fail(kind, callers, cif)
        now = self._clock()
        for caller in callers:
            name = self.shared._name("fails", kind, caller, cif)

            def add(c, name=name):
                p = c.pipeline()
                p.zadd(name, {secrets.token_hex(8): now})
                p.zremrangebyscore(name, "-inf", now - WINDOW_S)
                p.expire(name, WINDOW_S)
                p.execute()
            self.shared._ask(add)

    def clear(self, kind: str, callers: tuple[str, ...], cif: str) -> None:
        super().clear(kind, callers, cif)
        for caller in callers:
            if not caller.startswith("ip:"):
                self.shared._ask(lambda c, n=self.shared._name("fails", kind, caller, cif): c.delete(n))
