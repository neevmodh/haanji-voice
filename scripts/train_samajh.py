"""Train HaanJi Samajh (backend/haanji/dialogue/samajh.py) from data/nlu/samajh_train.yaml.

    uv run --with scikit-learn --with numpy python scripts/train_samajh.py

Leakage check: a training phrase that is (nearly) a sentence of any test set in bench/ is dropped before training.
The "not sure" threshold is chosen on the training phrases only, by cross-validation. Test sets are never used to choose it.
"""
from __future__ import annotations

import base64
import gzip
import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import yaml
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from haanji.dialogue.samajh import MODEL, SIZE, features, sound  # noqa: E402

TESTS = ("heldout_cases", "heldout_b_cases", "nlu_cases", "heldout_d")
WANT_PRECISION = 0.93
POLITE = {"en": ("please ", " please"), "hinglish": ("bhai ", " na please"), "hi": ("सुनिए ", " प्लीज"),
          "mr": ("अहो ", " कृपया"), "gu": ("ભાઈ ", " પ્લીઝ")}


def sounds(t: str) -> str:
    return " ".join(sound(w) for w in t.lower().split())


def test_sentences() -> list[str]:
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                out.append(sounds(v)) if k in ("text", "say", "caller") and isinstance(v, str) else walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for name in TESTS:
        walk(yaml.safe_load((ROOT / "bench" / f"{name}.yaml").read_text(encoding="utf-8")))
    return out


def matrix(texts):
    rows, cols, vals = [], [], []
    for i, t in enumerate(texts):
        for k, v in features(t).items():
            rows.append(i), cols.append(k), vals.append(v)
    return csr_matrix((vals, (rows, cols)), shape=(len(texts), SIZE))


def main() -> None:
    held, data, dropped = test_sentences(), [], []
    for intent, langs in yaml.safe_load((ROOT / "data/nlu/samajh_train.yaml").read_text(encoding="utf-8")).items():
        for lang, line in langs.items():
            for phrase in line.split(" | "):
                s = sounds(phrase)
                if any(SequenceMatcher(None, s, h).ratio() >= 0.85 for h in held if abs(len(h) - len(s)) <= 0.4 * len(s)):
                    dropped.append(phrase)
                else:
                    data.append((phrase, intent, lang))
    texts, y = [d[0] for d in data], np.array([d[1] for d in data])
    labels = sorted(set(y))

    def fit(rows):
        """Train on these phrases plus their polite variants: polite words must not change the meaning."""
        t = [v for i in rows for v in (texts[i], POLITE[data[i][2]][0] + texts[i], texts[i] + POLITE[data[i][2]][1])]
        return LogisticRegression(C=10, max_iter=3000, class_weight="balanced").fit(matrix(t), np.repeat(y[rows], 3))
    # each phrase is scored by a model that saw neither it nor its variants, trained exactly like the final one
    prob = np.zeros((len(texts), len(labels)))
    for train, test in StratifiedKFold(8, shuffle=True, random_state=7).split(texts, y):
        prob[test] = fit(train).predict_proba(matrix([texts[i] for i in test]))
    best, guess = prob.max(1), np.array(labels)[prob.argmax(1)]
    threshold = 0.95
    for t in np.arange(0.30, 0.96, 0.01):
        said = (best >= t) & (guess != "unknown")
        if said.sum() and (guess[said] == y[said]).mean() >= WANT_PRECISION:
            threshold = round(float(t), 2)
            break
    said = (best >= threshold) & (guess != "unknown")
    wanted = y != "unknown"
    print(f"{len(texts)} phrases, {len(labels)} intents, {len(dropped)} dropped for being close to a test sentence")
    print(f"cross-validation: right with no threshold {np.mean(guess == y):.0%}; threshold {threshold}: answers "
          f"{(said & wanted).sum() / wanted.sum():.0%} of requests, {np.mean(guess[said] == y[said]):.0%} of answers right, "
          f"answers {np.mean(said[~wanted]):.0%} of background talk")
    clf = fit(np.arange(len(texts)))
    assert list(clf.classes_) == labels
    scale = float(np.abs(clf.coef_).max() / 127)
    weights = np.clip(np.round(clf.coef_.T / scale), -127, 127).astype(np.int8)
    doc = {"size": SIZE, "labels": labels, "bias": [round(float(b), 5) for b in clf.intercept_], "scale": scale,
           "threshold": threshold, "weights": base64.b64encode(weights.tobytes()).decode()}
    MODEL.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
    print(f"wrote {MODEL.relative_to(ROOT)}, {MODEL.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
