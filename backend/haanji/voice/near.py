"""Keep the caller, drop the television.

A browser's noise suppression removes hum and traffic, not other people talking: a film in the room was answered as if
the caller had said it (26 December 2026). The caller sits closest to the microphone and is the loudest voice, so this
learns how loud that is and replaces anything much quieter with silence. Until someone has spoken, everything passes.
"""
from __future__ import annotations

import array
import math
from collections import deque
from statistics import median

BLOCK_MS = 40
BLOCK_BYTES = 1280        # 40 ms of 16 kHz 16-bit sound; a phone line sends 20 ms at a time, so two are joined
QUIET_DB = -50.0          # below this nobody is talking
GAP_PHONE_DB = 12.0       # gentler on a phone: a caller's own loudness varied by 13 dB in one real call
GAP_DB = 9.0              # this much quieter than the caller is someone, or something, further away
FORGET_AFTER = 150        # blocks: 6 s of only quieter voices, so perhaps the caller moved back ...
FORGET_DB_PER_S = 0.5     # ... and is let in again
LEARN_BLOCKS = 10         # 400 ms of voice: a cough or a door is shorter and teaches nothing
FIRST_BLOCKS = 40         # the first second or so of voice is learned quickly
RISE_FIRST, RISE = 0.3, 0.05
KEEP_BLOCKS = 8           # after the caller's last loud block, the soft end of the word still passes
BEFORE_BLOCKS = 6         # and so does the soft start of the next one


def level_db(pcm: bytes) -> float:
    v = array.array("h", pcm[: len(pcm) // 2 * 2])
    if not v:
        return -100.0
    return 20 * math.log10(max(1e-5, math.sqrt(sum(x * x for x in v[::2]) / len(v[::2])) / 32768))


class NearVoice:
    """Feed 16 kHz 16-bit mono PCM; get back what to send on (b"" until a block is full).
    Same length of time, except for a word's soft start."""

    def __init__(self, gap_db: float | None = None) -> None:
        self.gap = GAP_DB if gap_db is None else gap_db
        self._part = b""
        self.near: float | None = None
        self.dropped = 0
        self._recent: deque[float] = deque(maxlen=LEARN_BLOCKS)
        self._before: deque[bytes] = deque(maxlen=BEFORE_BLOCKS)
        self._keep = self._heard = self._only_quiet = 0

    def __call__(self, pcm: bytes) -> bytes:
        self._part += pcm
        whole = len(self._part) // BLOCK_BYTES * BLOCK_BYTES
        ready, self._part = self._part[:whole], self._part[whole:]
        return b"".join(self._block(ready[i:i + BLOCK_BYTES]) for i in range(0, whole, BLOCK_BYTES))

    def _block(self, pcm: bytes) -> bytes:
        db = level_db(pcm)
        self._recent.append(db)
        if len(self._recent) == LEARN_BLOCKS and (usual := median(self._recent)) > QUIET_DB:
            # a little at a time: one shout does not shut out the same caller's normal voice
            rise = RISE_FIRST if self._heard < FIRST_BLOCKS else RISE
            self.near = usual if self.near is None else max(self.near, self.near + (usual - self.near) * rise)
        if self.near is None or db >= self.near - self.gap:
            self._keep, self._only_quiet = KEEP_BLOCKS, 0
            self._heard += db > QUIET_DB
            held, self._before = b"".join(self._before), deque(maxlen=BEFORE_BLOCKS)
            return held + pcm
        if self._keep:
            self._keep -= 1
            return pcm
        if db > QUIET_DB:
            self.dropped += 1
            self._only_quiet += 1
            if self._only_quiet > FORGET_AFTER:
                self.near -= FORGET_DB_PER_S * BLOCK_MS / 1000
        self._before.append(pcm)
        return bytes(len(pcm))
