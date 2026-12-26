"""Keep the audio of fixed, approved sentences, so they start at once instead of being synthesized on every call.

Only a sentence that is written word for word in a reply pack or an approved knowledge card is kept. A sentence with
anything of the caller's in it (name, balance, card ending, reference number) is not in that list, so it is never stored.
HAANJI_VOICE_CACHE names a folder that survives a restart; without it the audio is kept in memory only.
"""
from __future__ import annotations

import hashlib
import os
import threading
from collections import OrderedDict
from pathlib import Path

from haanji.voice.chunking import sentences
from haanji.voice.sarvam import TtsResult

MAX_IN_MEMORY = 600


def fixed_sentences(kb) -> frozenset[str]:
    """Every sentence HaanJi can say that never changes from caller to caller."""
    from haanji.dialogue.templates import T
    texts = [t for by_lang in T.values() for t in by_lang.values() if "{" not in t]
    texts += [kb.render(card, lang) for card in kb.cards for lang in ("en", "hinglish", "hi", "mr", "gu")]
    return frozenset(s for t in texts for s in sentences(t))


class CachedVoice:
    """Same `synthesize` call as the voice it wraps."""

    _memory: OrderedDict[str, TtsResult] = OrderedDict()      # shared by every call on this server
    _lock = threading.Lock()

    def __init__(self, voice, fixed: frozenset[str], folder: str | None = None):
        self.voice, self.fixed = voice, fixed
        folder = folder if folder is not None else os.environ.get("HAANJI_VOICE_CACHE", "")
        self.folder = Path(folder) if folder else None

    def __getattr__(self, name):
        return getattr(self.voice, name)

    def _key(self, text: str, lang: str, kw: dict) -> str:
        who = (getattr(self.voice, "tts_model", ""), self.voice.speaker_for(lang) if hasattr(self.voice, "speaker_for") else "",
               getattr(self.voice, "dict_id", ""))
        if "pace" in kw and (how := getattr(self.voice, "delivery", "")):
            who = (*who, how)                  # the way "slowly" is asked for has changed: old slow audio is not used again
        return hashlib.sha256(repr((who, lang, sorted(kw.items()), text)).encode()).hexdigest()

    def synthesize(self, text: str, lang: str, **kw) -> TtsResult:
        if text not in self.fixed:
            return self.voice.synthesize(text, lang, **kw)
        key, codec = self._key(text, lang, kw), kw.get("codec", "mp3")
        with self._lock:
            hit = self._memory.get(key)
            if hit:
                self._memory.move_to_end(key)
        if hit is None and self.folder:
            try:
                hit = TtsResult((self.folder / key).read_text(), codec, 0.0)
            except OSError:
                hit = None
        if hit is None:
            made = self.voice.synthesize(text, lang, **kw)
            if made.audio_b64 and made.codec == codec:
                hit = TtsResult(made.audio_b64, codec, 0.0)
                self._write(key, made.audio_b64)
            else:
                return made
            self._remember(key, hit)
            return made
        self._remember(key, hit)
        return hit

    def _remember(self, key: str, audio: TtsResult) -> None:
        with self._lock:
            self._memory[key] = audio
            while len(self._memory) > MAX_IN_MEMORY:
                self._memory.popitem(last=False)

    def _write(self, key: str, audio_b64: str) -> None:
        if not self.folder:
            return
        try:                                            # a full or read-only disk never breaks a call
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.folder / f"{key}.{threading.get_ident()}.tmp"
            tmp.write_text(audio_b64)
            tmp.replace(self.folder / key)
        except OSError:
            pass
