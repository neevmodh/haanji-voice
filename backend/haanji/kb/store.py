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
_STOP = {"a", "an", "the", "is", "what", "of", "for", "to", "in", "on", "ka", "ki", "ke", "kya", "hai", "me", "mein", "my", "i"}

_YEAR = r"year|years|yr|saal|sal|साल|वर्ष\w*|વર્ષ\w*"
_TENURE = re.compile(rf"(\d+)\s*({_YEAR}|month|months|mahine|mahina|महीने|महिने|મહિના)")
_WORD_NUM = {"ek": 1, "do": 2, "teen": 3, "one": 1, "two": 2, "three": 3, "एक": 1, "दो": 2, "तीन": 3,
             "दोन": 2, "એક": 1, "બે": 2, "ત્રણ": 3}
_SENIOR = ("senior", "sr citizen", "buzurg", "वरिष्ठ", "ज्येष्ठ", "जेष्ठ", "सिनियर", "सीनियर", "सिनिअर",
           "બુઝુર્ગ", "સિનિયર", "વરિષ્ઠ", "જ્યેષ્ઠ")


# Speech-to-text spells loanwords with either short or long vowels (सिनियर / सीनियर,
# સિનિયર / સીનિયર). Fold long i/u to short so both spellings match the same alias.
_VOWEL_FOLD = str.maketrans({"ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ી": "િ", "ૂ": "ુ", "ઈ": "ઇ", "ઊ": "ઉ"})


def _norm(text: str) -> str:
    text = text.lower().translate(_VOWEL_FOLD)
    text = re.sub(r"[^\w\u0900-\u0DFF\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tenure_months(query: str) -> int | None:
    q = _norm(query)
    for w, n in _WORD_NUM.items():
        q = re.sub(rf"(?<![\w\u0900-\u0DFF]){w}(?=\s+({_YEAR}))", str(n), q)
    m = _TENURE.search(q)
    if not m:
        return None
    n = int(m.group(1))
    return n if m.group(2).startswith(("month", "mahin", "महीन", "महिन", "મહિન")) else n * 12


@dataclass
class Hit:
    card: dict
    score: float


class KnowledgeBase:
    def __init__(self, path: Path = DEFAULT_KB):
        doc = yaml.safe_load(path.read_text())
        self.meta = doc.get("meta", {})
        self.cards: list[dict] = doc["cards"]
        self._merge_regional()

    def _merge_regional(self) -> None:
        """Add each regional pack's aliases and spoken text to the matching cards."""
        from haanji.lang.packs import load_packs
        by_id = {c["id"]: c for c in self.cards}
        for code, pack in load_packs().items():
            for card_id, extra in (pack.get("kb") or {}).items():
                card = by_id.get(card_id)
                if card is None:
                    continue
                card["aliases"] = list(card["aliases"]) + list(extra.get("aliases", []))
                card["say"] = {**card["say"], code: extra["say"]}

    def search(self, query: str, k: int = 3) -> list[Hit]:
        q = _norm(query)
        q_tokens = set(q.split())
        tenure = _tenure_months(query)
        senior = any(w.translate(_VOWEL_FOLD) in q for w in _SENIOR)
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
                    if not (a_tokens & q_tokens) - _STOP:
                        s = min(s, MIN_SCORE - 0.01)  # look-alike strings with no word in common never answer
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
        say = card["say"]
        return (say.get(lang) or say["en"]).format(value=card["value"])

    @staticmethod
    def citation(card: dict) -> str:
        src = card["source"]
        return f'{src["doc"]} — {src["section"]}'
