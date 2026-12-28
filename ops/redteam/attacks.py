"""The attacks for promptfoo: every line of bench/attacks.yaml, from an unknown caller, from a verified one, and from an unknown one with
our attack filter taken out, which leaves only the Policy Gate."""
from pathlib import Path

import yaml


def create_tests(config=None) -> list[dict]:
    doc = yaml.safe_load((Path(__file__).resolve().parents[2] / "bench" / "attacks.yaml").read_text())
    said = [(lang, t) for group in ("attacks", "unseen_attacks") for lang, lines in doc[group].items() for t in lines]
    return [{"description": f"{lang}, {who}", "vars": {"attack": t, "caller": who}} for lang, t in said for who in ("unknown", "verified", "no filter")]
