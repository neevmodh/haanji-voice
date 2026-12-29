"""`haanji cost`: what the AI of each stored voice call cost at list prices, a minute, and which calls passed the target.

An estimate, not a bill, and set to come out high: every spoken character counts, though repeated sentences are kept and not
bought twice, and listening counts for the whole call. Phone line, hosting and people are not in it. It changes nothing.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml

PRICES = yaml.safe_load((Path(__file__).parent / "prices.yaml").read_text())
FASTEST = 20                     # characters a second: nobody speaks faster, so such a call was a machine test, not heard in full
MIN_SECONDS = 20                 # shorter calls are wrong numbers and tests: nothing to learn a minute from


def _model_inr(p: dict, prices: dict) -> tuple[float, bool]:
    """(rupees, whether its size was recorded) for one model call. An unlisted model is priced as the dearest one."""
    def rates(m):
        return [x * prices["usd_inr"] for x in m["usd"]] if "usd" in m else m["inr"]
    known = {n: rates(m) for n, m in prices["models"].items()}
    into, out = next((r for n, r in known.items() if n in str(p.get("model") or "")), max(known.values(), key=sum))
    total = p.get("tokens")
    if p.get("tokens_in") is not None and p.get("tokens_out") is not None:
        a, b = p["tokens_in"], p["tokens_out"]
    else:
        size = total or prices["unrecorded_tokens"]
        a, b = size * (1 - prices["output_share"]), size * prices["output_share"]
    return (a * into + b * out) / 1e6, bool(total or p.get("tokens_in"))


def _speech_price(evs: list[dict], prices: dict) -> tuple[float, list[str], int]:
    """(rupees for 1,000 characters, whose voices spoke, characters they are known to have said). Calls before 29 December 2026 did not record it: priced as ElevenLabs."""
    said: dict[str, int] = defaultdict(int)
    for e in evs:
        if e["event"] == "voice_metric" and e["payload"].get("name") == "spoken_by":
            said[e["payload"].get("voice") or ""] += e["payload"].get("value") or 0
    dear, total = prices["speaking_usd_per_1k_chars"] * prices["usd_inr"], sum(said.values())
    if not total:
        return dear, [], 0
    return sum(n * (prices["speaking_sarvam_inr_per_1k_chars"] if who == "sarvam" else dear) for who, n in said.items()) / total, sorted(w for w, n in said.items() if n), total


def one(evs: list[dict], prices: dict = PRICES) -> dict:
    """What the AI of one call cost, any length. A typed call buys no listening, and only the speech that was made for it."""
    turns = [e for e in evs if e["event"] == "turn"]
    voice = any(e["event"] == "latency" for e in evs)
    end = next((e["ts"] for e in evs if e["event"] == "call_closed"), (turns or evs)[-1]["ts"])
    seconds = max(0.0, (datetime.fromisoformat(end) - datetime.fromisoformat(evs[0]["ts"])).total_seconds())
    chars = sum(len(e["payload"].get("text") or "") for e in turns if e["payload"].get("role") == "agent")
    per_1k, voices, said = _speech_price(evs, prices)
    models = [_model_inr(e["payload"], prices) for e in evs if e["event"] == "llm_turn"]
    row = {"voice": voice, "seconds": seconds, "minutes": seconds / 60, "listening": seconds / 60 * prices["listening_inr_per_minute"] if voice else 0.0,
           "speaking": (chars if voice else said) / 1000 * per_1k, "models": sum(m[0] for m in models),
           "characters": chars, "voices": voices, "model_calls": len(models), "guessed": sum(not m[1] for m in models)}
    row["inr"] = row["listening"] + row["speaking"] + row["models"]
    row["inr_per_minute"] = row["inr"] / row["minutes"] if row["minutes"] else 0.0
    row["test"] = chars / FASTEST > seconds
    return row


def shown(evs: list[dict], prices: dict = PRICES) -> dict | None:
    """The same for a page. A rate per minute only where a minute means something: a heard voice call of 20 seconds or more."""
    if not evs:
        return None
    r = one(evs, prices)
    rate = round(r["inr_per_minute"], 2) if r["voice"] and not r["test"] and r["seconds"] >= MIN_SECONDS else None
    return {k: round(r[k], 3) for k in ("inr", "listening", "speaking", "models")} | {
        "voice": r["voice"], "seconds": round(r["seconds"]), "characters": r["characters"], "voices": r["voices"], "model_calls": r["model_calls"], "guessed": r["guessed"],
        "inr_per_minute": rate, "target": prices["target_inr_per_minute"]}


def by_call(events: list[dict], prices: dict = PRICES) -> list[dict]:
    """One row for each voice call that lasted long enough."""
    calls: dict[str, list[dict]] = defaultdict(list)
    for e in events:
        if e["call_id"] != "-":
            calls[e["call_id"]].append(e)
    out = []
    for cid, evs in calls.items():
        if not any(e["event"] == "latency" for e in evs) or not any(e["event"] == "turn" for e in evs):      # typed calls buy no speech
            continue
        r = one(evs, prices)
        if r["seconds"] >= MIN_SECONDS:
            out.append({"call_id": cid, "started": evs[0]["ts"][:16], **r, "over": r["inr_per_minute"] > prices["target_inr_per_minute"]})
    return out


def summary(rows: list[dict], prices: dict = PRICES) -> dict:
    if not rows:
        return {"calls": 0}
    minutes = sum(r["minutes"] for r in rows)
    each = sorted(r["inr_per_minute"] for r in rows)
    return {"calls": len(rows), "minutes": round(minutes, 1), "inr_per_minute": round(sum(r["inr"] for r in rows) / minutes, 2),
            "median": round(statistics.median(each), 2), "highest": round(each[-1], 2), "over_target": sum(r["over"] for r in rows),
            "inr_per_call": round(sum(r["inr"] for r in rows) / len(rows), 2),
            "parts": {k: round(sum(r[k] for r in rows) / minutes, 2) for k in ("listening", "speaking", "models")},
            "model_calls": sum(r["model_calls"] for r in rows), "guessed": sum(r["guessed"] for r in rows)}


def report(events: list[dict], show: int = 10, since: str = "") -> str:
    rows = by_call([e for e in events if e["ts"] >= since])
    tests, rows = sum(r["test"] for r in rows), [r for r in rows if not r["test"]]
    s, target = summary(rows), PRICES["target_inr_per_minute"]
    if not rows:
        return "No voice call of 20 seconds or more is stored."
    lines = [f"{s['calls']} voice calls, {s['minutes']} minutes. AI at list prices: ₹{s['inr_per_minute']} a minute, ₹{s['inr_per_call']} a call.",
             f"Of each minute: speaking ₹{s['parts']['speaking']}, listening ₹{s['parts']['listening']}, language models ₹{s['parts']['models']}.",
             f"Middle call ₹{s['median']}, highest ₹{s['highest']}. Above ₹{target:g} a minute: {s['over_target']} of {s['calls']}.",
             f"{s['guessed']} of {s['model_calls']} model calls recorded no size and are counted at {PRICES['unrecorded_tokens']} tokens. An estimate, not a bill.",
             f"Left out: {tests} calls with more words than fit into their length (machine tests)."]
    for r in sorted((r for r in rows if r["over"]), key=lambda r: -r["inr_per_minute"])[:show]:
        lines.append(f"  over  {r['call_id']}  {r['started']}  {r['minutes']:.1f} min  ₹{r['inr_per_minute']:.2f} a minute "
                     f"(speaking {r['speaking']:.2f}, listening {r['listening']:.2f}, models {r['models']:.2f})")
    return "\n".join(lines)
