"""The voice of a call, one small encrypted file for each thing that was said.

Clip `caller-3` belongs to the caller's third turn in the call's record, `agent-3-0`, `agent-3-1`... to the sentences of
HaanJi's third. So one block on the call page can show its words and play its voice.

- On only where HAANJI_RECORDINGS names a folder and the server has a key. The greeting tells every caller about it.
- Encrypted like the ledger (AES-256-GCM, its own key). A clip only opens as the clip it was saved as.
- A turn in which the caller said something that the record masks (a code, a PIN, a card or ID number) is never saved.
  Keypad digits make no sound here at all.
- Deleted after HAANJI_RECORDING_DAYS (30), or at once when the caller forgets their calls."""
from __future__ import annotations

import contextlib
import io
import os
import re
import secrets
import shutil
import time
import wave
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from haanji.crypto import derive

MAX_CLIP_BYTES = 4_000_000            # about two minutes of 16 kHz sound
MAX_TOTAL_BYTES = 3_000_000_000       # then nothing new is saved until old calls are deleted
TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg"}
_ID, _CLIP = re.compile(r"[A-Za-z0-9_-]{4,64}"), re.compile(r"(caller-\d{1,3}|agent-\d{1,3}-\d{1,2})\.(wav|mp3)")


def wav(pcm: bytes, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm[: len(pcm) // 2 * 2])
    return out.getvalue()


class Recordings:
    def __init__(self, folder: str | None = None):
        folder = os.environ.get("HAANJI_RECORDINGS", "") if folder is None else folder
        self.root, self._key = Path(folder) if folder else None, derive("recordings")
        try:
            self.days = max(1, int(os.environ.get("HAANJI_RECORDING_DAYS", "30")))
        except ValueError:
            self.days = 30
        self._size, self._size_at = 0, 0.0

    @property
    def enabled(self) -> bool:
        return self.root is not None and self._key is not None

    def _folder(self, call_id: str) -> Path | None:
        return self.root / call_id if self.enabled and _ID.fullmatch(call_id or "") else None

    def _full(self) -> bool:
        if time.time() - self._size_at > 300:
            self._size_at, self._size = time.time(), sum(f.stat().st_size for f in self.root.glob("*/*.enc"))
        return self._size > MAX_TOTAL_BYTES

    def save(self, call_id: str, name: str, data: bytes, kind: str) -> bool:
        """`name`: caller-3 or agent-3-0. Never raises: a full disk must not end a call."""
        folder, clip = self._folder(call_id), f"{name}.{kind}"
        if folder is None or not data or len(data) > MAX_CLIP_BYTES or not _CLIP.fullmatch(clip):
            return False
        try:
            if self._full():
                return False
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            nonce = secrets.token_bytes(12)
            tmp = folder / f".{secrets.token_hex(6)}"
            tmp.write_bytes(nonce + AESGCM(self._key).encrypt(nonce, data, f"{call_id}/{clip}".encode()))
            os.replace(tmp, folder / f"{clip}.enc")
            self._size += len(data)
            return True
        except OSError:
            return False

    def clips(self, call_id: str) -> list[str]:
        folder = self._folder(call_id)
        if folder is None or not folder.is_dir():
            return []
        found = [f.name[:-4] for f in folder.glob("*.enc") if _CLIP.fullmatch(f.name[:-4])]
        return sorted(found, key=lambda n: [int(x) for x in re.findall(r"\d+", n.split(".")[0])])

    def read(self, call_id: str, clip: str) -> tuple[bytes, str] | None:
        """(sound, media type), or None: no such clip, or the file was changed or moved."""
        folder = self._folder(call_id)
        if folder is None or not _CLIP.fullmatch(clip or ""):
            return None
        try:
            raw = (folder / f"{clip}.enc").read_bytes()
            return AESGCM(self._key).decrypt(raw[:12], raw[12:], f"{call_id}/{clip}".encode()), TYPES[clip.rsplit(".", 1)[1]]
        except (OSError, InvalidTag, ValueError):
            return None

    def attach(self, call_id: str, steps: list[dict]) -> list[dict]:
        """Puts the clips of each turn on its step: the nth caller step has caller-n, the nth reply agent-n-0, agent-n-1..."""
        have: dict[str, list[str]] = {}
        for c in self.clips(call_id):
            have.setdefault("-".join(c.split(".")[0].split("-")[:2]), []).append(c)
        n = {"caller": 0, "agent": 0}
        for s in steps:
            if s["type"] in n:
                n[s["type"]] += 1
                if clips := have.get(f"{s['type']}-{n[s['type']]}"):
                    s["voice"] = clips
        return steps

    def forget(self, call_ids: list[str]) -> int:
        done = 0
        for c in call_ids:
            folder = self._folder(c)
            if folder is not None and folder.is_dir():
                shutil.rmtree(folder, ignore_errors=True)
                done += 1
        return done

    def prune(self, now: float | None = None) -> int:
        """Deletes the voice of calls older than the limit. Their written record stays."""
        if not self.enabled or not self.root.is_dir():
            return 0
        limit, old = (now or time.time()) - self.days * 86400, []
        for f in self.root.iterdir():
            with contextlib.suppress(OSError):
                if f.is_dir() and f.stat().st_mtime < limit:
                    old.append(f.name)
        return self.forget(old)


class CallTape:
    """What one live call saves: it follows the turns of the engine, so that every clip has the number of its turn."""
    PRE_ROLL = 2 * 16000 * 2                    # sound kept from before the first recognised word: 2 s
    LONGEST = 60 * 16000 * 2

    def __init__(self, store: Recordings, engine):
        self.store, self.e = store, engine
        self._pcm, self._talking = bytearray(), False
        self._reply = (0, 0)                    # the reply being spoken, and how many of its sentences are saved

    @property
    def on(self) -> bool:
        return self.store.enabled

    def turns(self, role: str) -> int:
        return sum(who == role for who, _ in self.e.history)

    # ---- the caller
    def hear(self, pcm: bytes) -> None:
        if self.on:
            self._pcm += pcm
            keep = self.LONGEST if self._talking else self.PRE_ROLL
            if len(self._pcm) > keep:
                del self._pcm[: len(self._pcm) - keep]

    def talking(self) -> None:
        self._talking = True

    def cut(self) -> bytes:
        """The caller's sentence is complete: its sound, and an empty tape for the next one."""
        pcm, self._pcm, self._talking = bytes(self._pcm), bytearray(), False
        return pcm

    def heard(self, words: str, sound: bytes, kind: str, before: int, awaiting: str | None) -> None:
        """Saves a caller's turn once the engine has taken it. `before`: caller turns before this one."""
        if not self.on or not sound or self.turns("caller") <= before:
            return
        written = next(t for who, t in reversed(self.e.history) if who == "caller")
        from haanji.lang.digits import normalize_spoken_digits
        # Roman Gujarati is written down in its own script, so the words may differ without anything being hidden
        if getattr(self.e, "turn_masked", written != words) or (awaiting == "otp" and re.search(r"\d", normalize_spoken_digits(words))):
            return                              # the record masks something here: its sound is not kept either
        self.store.save(self.e.s.call_id, f"caller-{self.turns('caller')}", wav(sound) if kind == "pcm" else sound, "wav")

    # ---- HaanJi
    def said(self, sound: bytes, codec: str, n: int | None = None) -> None:
        """Saves one spoken sentence of reply `n` (the newest). `codec`: wav, mp3, or mulaw (a phone line)."""
        if not self.on or not sound:
            return
        n = n or self.turns("agent")
        part = self._reply[1] if self._reply[0] == n else sum(
            c.startswith(f"agent-{n}-") for c in self.store.clips(self.e.s.call_id))
        if codec == "mulaw":
            from haanji.voice.telephony import mulaw8k_to_pcm16k
            sound, codec = wav(mulaw8k_to_pcm16k(sound)), "wav"
        if codec in TYPES and self.store.save(self.e.s.call_id, f"agent-{n}-{part}", sound, codec):
            self._reply = (n, part + 1)
