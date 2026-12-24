"""Many text calls at once against a running HaanJi server.

What it measures: the engine, the Policy Gate, the audit writes and the web server, over the network. What it does not:
speech. No speech credits are used. Every caller also checks that the reply is about their own card, so a mix-up
between calls counts as an error.
"""
from __future__ import annotations

import asyncio
import re
import statistics
import time
import uuid
from collections import Counter

TURNS = ("2 saal ki fd ka rate kya hai", "home loan chahiye", "30 lakh, 20 saal", "9 percent", "debit card status batao", "#", "aur kuch nahi")


def p(values: list[float], q: float) -> float:
    v = sorted(values)
    return round(v[min(len(v) - 1, int(q * len(v)))], 1) if v else 0.0


async def _one(client, customer: dict, out: dict) -> None:
    card = re.findall(r"\d{4}", str(customer["debit_card_last4_hint"]))[-1]
    headers: dict = {}

    async def post(path: str, body: dict) -> dict | None:
        t0 = time.perf_counter()
        try:
            r = await client.post(path, json=body, headers=headers)
        except Exception as err:                         # noqa: BLE001 - a dropped connection is a result here
            out["errors"][type(err).__name__] += 1
            return None
        out["ms"].append((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            out["errors"][f"HTTP {r.status_code}"] += 1
            return None
        d = r.json()
        if d.get("state"):
            headers["X-HaanJi-State"] = d["state"]
        return d

    d = await post("/api/calls", {"customer_index": customer["index"], "visitor": uuid.uuid4().hex})
    if not d:
        return
    cid = d["call_id"]
    for t in TURNS:
        d = await post(f"/api/calls/{cid}/say", {"text": card if t == "#" else t})
        if not d:
            return
        text = d.get("text") or d["reply"]["text"]
        if (t == "9 percent" and "26,992" not in text) or (t == "#" and card not in text):
            out["errors"]["wrong or mixed-up reply"] += 1
            return
    out["finished"] += 1


async def _run(url: str, calls: int) -> dict:
    import httpx
    out = {"ms": [], "errors": Counter(), "finished": 0}
    limits = httpx.Limits(max_connections=calls, max_keepalive_connections=calls)
    async with httpx.AsyncClient(base_url=url.rstrip("/"), timeout=30, limits=limits) as client:
        customers = [c for c in (await client.get("/api/demo/customers")).json() if "Debit card" in " ".join(c["refs"])]
        t0 = time.perf_counter()
        await asyncio.gather(*(_one(client, customers[i % len(customers)], out) for i in range(calls)))
        out["seconds"] = round(time.perf_counter() - t0, 1)
    return {"calls": calls, "finished": out["finished"], "requests": len(out["ms"]), "seconds": out["seconds"], "errors": dict(out["errors"]),
            "ms": {"p50": round(statistics.median(out["ms"]), 1) if out["ms"] else 0.0, "p95": p(out["ms"], 0.95), "max": p(out["ms"], 1.0)}}


def run(url: str, calls: int = 50) -> dict:
    return asyncio.run(_run(url, calls))
