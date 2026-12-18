"""Replies in the caller's own language through Sarvam translation.

For languages Bulbul can speak but that have no reviewed reply pack (Punjabi, Bengali, Odia, Tamil, Telugu,
Kannada, Malayalam), HaanJi's approved reply is translated just before it is spoken. The reply itself is still
made by the dialogue engine and the Policy Gate; only its wording changes. A translation is used only when every
number in the reply (amounts, dates, card endings, reference IDs) comes back unchanged; otherwise the original
reply is spoken.

  SARVAM_API_KEY       enables it
  HAANJI_TRANSLATE=0   turns it off
"""
from __future__ import annotations

import os
import re
from collections import OrderedDict

import httpx

from haanji.lang.registry import sarvam_code

BASE = "https://api.sarvam.ai"
_NUMBERS = re.compile(r"\d+(?:[.,]\d+)*")
_SOURCE = {"en": "en-IN", "hinglish": "hi-IN", "hi": "hi-IN", "mr": "mr-IN", "gu": "gu-IN"}


def numbers(text: str) -> list[str]:
    return sorted(n.replace(",", "") for n in _NUMBERS.findall(text))


class Translator:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None, cache_size: int = 512):
        self.key = api_key if api_key is not None else os.environ.get("SARVAM_API_KEY", "")
        self._client = client or httpx.Client(base_url=BASE, timeout=httpx.Timeout(6.0, connect=3.0))
        self._cache: OrderedDict[tuple[str, str, str], str | None] = OrderedDict()
        self._size = cache_size

    @property
    def enabled(self) -> bool:
        return bool(self.key) and os.environ.get("HAANJI_TRANSLATE", "1") != "0"

    def translate(self, text: str, src: str, dst: str) -> str | None:
        """`text` from pack language `src` into caller language `dst`, or None if it can't be trusted."""
        if not text.strip() or not self.enabled:
            return None
        k = (text, src, dst)
        if k in self._cache:
            self._cache.move_to_end(k)
            return self._cache[k]
        out = self._call(text, src, dst)
        if out is not None and numbers(out) != numbers(text):
            out = None                                   # a number changed or went missing: speak the original
        self._cache[k] = out
        if len(self._cache) > self._size:
            self._cache.popitem(last=False)
        return out

    def _call(self, text: str, src: str, dst: str) -> str | None:
        body = {"input": text[:1000], "source_language_code": _SOURCE.get(src, "en-IN"),
                "target_language_code": sarvam_code(dst), "model": "mayura:v1", "mode": "modern-colloquial",
                "speaker_gender": "Female", "numerals_format": "international"}
        try:
            r = self._client.post("/translate", headers={"api-subscription-key": self.key}, json=body)
            if r.status_code != 200:
                return None
            return (r.json().get("translated_text") or "").strip() or None
        except (httpx.HTTPError, ValueError):
            return None


_SHARED: Translator | None = None


def shared() -> Translator:
    """One translator per process, so its cache is shared across calls."""
    global _SHARED
    if _SHARED is None:
        _SHARED = Translator()
    return _SHARED
