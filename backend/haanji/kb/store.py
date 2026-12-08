"""Grounded knowledge base built from fact cards.

Every product fact (rate, document list, benefit) is a typed card with its source and
effective date. Answers are rendered from the card's own template, so the agent can only
say numbers that exist in approved content. If nothing matches well enough, the agent says
it doesn't know and offers a transfer instead of guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import yaml

DEFAULT_KB = Path(__file__).resolve().parents[3] / "data" / "kb" / "sample_fact_cards.yaml"
MIN_SCORE = 0.55

_TENURE = re.compile(r"(\d+)\s*(year|years|yr|saal|sal|साल|month|months|mahine|mahina|महीने)")
_WORD_NUM = {"ek": 1, "do": 2, "teen": 3, "one": 1, "two": 2, "three": 3, "एक": 1, "दो": 2, "तीन": 3}


def _norm(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\wऀ-ॿ\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tenure_months(query: str) -> int | None:
    q = _norm(query)
    for w, n in _WORD_NUM.items():
        q = re.sub(rf"(?<!\w){w}(?=\s+(saal|sal|year|years|साल))", str(n), q)
    m = _TENURE.search(q)
    if not m:
        return None
    n = int(m.group(1))
    return n if m.group(2).startswith(("month", "mahin", "महीन")) else n * 12


@dataclass
class Hit:
    card: dict
    score: float


class KnowledgeBase:
    def __init__(self, path: Path = DEFAULT_KB):
        doc = yaml.safe_load(path.read_text())
        self.meta = doc.get("meta", {})
        self.cards: list[dict] = doc["cards"]

    def search(self, query: str, k: int = 3) -> list[Hit]:
        q = _norm(query)
        q_tokens = set(q.split())
        tenure = _tenure_months(query)
        senior = any(w in q for w in ("senior", "sr citizen", "buzurg", "वरिष्ठ"))
        hits = []
        for card in self.cards:
            best = 0.0
            for alias in card["aliases"]:
                a = _norm(alias)
                if a and a in q:
                    s = 1.0 + len(a) / 200
                else:
                    a_tokens = set(a.split())
                    overlap = len(a_tokens & q_tokens) / max(1, len(a_tokens))
                    fuzzy = max((SequenceMatcher(None, a, q[i:i + len(a)]).ratio()
                                 for i in range(0, max(1, len(q) - len(a) + 1), 2)), default=0)
                    s = max(overlap * 0.9, fuzzy * 0.85)
                best = max(best, s)
            if "tenure_months" in card and tenure is not None:
                best += 0.3 if card["tenure_months"] == tenure else -0.3
            if card.get("audience") == "senior_citizen":
                best += 0.3 if senior else -0.2
            elif card.get("audience") == "general" and senior:
                best -= 0.3
            hits.append(Hit(card, round(best, 3)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return [h for h in hits[:k] if h.score >= MIN_SCORE]

    def by_id(self, card_id: str) -> dict:
        return next(c for c in self.cards if c["id"] == card_id)

    def recommend(self, need: str) -> list[dict]:
        return [c for c in self.cards if need in c.get("recommend_for", [])]

    @staticmethod
    def render(card: dict, lang: str) -> str:
        return card["say"][lang].format(value=card["value"])

    @staticmethod
    def citation(card: dict) -> str:
        src = card["source"]
        return f'{src["doc"]} — {src["section"]}'
