"""Load regional reply packs from data/lang/*.yaml.

A pack supplies every reply sentence, status word, department name, month name and the
spoken text of every knowledge card for one language. Packs only change wording: numbers,
card endings and reference IDs are filled in by code from system data.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

LANG_DIR = Path(__file__).resolve().parents[3] / "data" / "lang"


@lru_cache(maxsize=1)
def load_packs(lang_dir: Path = LANG_DIR) -> dict[str, dict]:
    packs = {}
    for f in sorted(lang_dir.glob("*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        if "meta" not in doc:      # backchannels.yaml and other data files that are not reply packs
            continue
        packs[doc["meta"]["language"]] = doc
    return packs


def pack_status() -> dict[str, str]:
    return {code: p["meta"].get("status", "unknown") for code, p in load_packs().items()}
