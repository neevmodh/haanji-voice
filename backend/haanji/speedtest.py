"""How long a caller really waits: from the last sound of their question to the first sound of HaanJi's answer, over the
streaming voice path of a running server.

The number HaanJi writes in its own log starts later, when the speech service says the caller has finished. That leaves
out the 0.5 s of silence the service waits for. This test plays recorded questions at normal speed and measures from outside,
so it includes that wait, the speech service, HaanJi, the voice service and the network. It spends a few speech credits.
"""
from __future__ import annotations

import asyncio
import json
import statistics
import struct
import time

import httpx

RATE, STEP_S = 16000, 0.1
QUESTIONS = [("en", "neha_en_customer", "What is the interest rate for a one year fixed deposit?"),
             ("en", "dev_en_conversational", "What documents do I need to open a savings account?"),
             ("hinglish", "amit_hi_conversational", "Home loan ka interest rate kya hai?"),
             ("hinglish", "kabir_hi_conversational", "Zero balance account hai kya?"),
             ("hi", "aditya_hi_conversational", "गोल्ड लोन कैसे मिलता है?"),
             ("hi", "mohit_hi_conversational", "एफडी समय से पहले तोड़ सकते हैं क्या?")]


def cut_silence(pcm: bytes, level: int = 500) -> bytes:
    """Without the quiet end of a recording, so that the clock starts at the last sound."""
    samples = struct.unpack(f"<{len(pcm) // 2}h", pcm[: len(pcm) // 2 * 2])
    last = next((i for i in range(len(samples) - 1, -1, -1) if abs(samples[i]) > level), len(samples) - 1)
    return pcm[: 2 * (last + 1)]


def clips(questions=QUESTIONS) -> list[bytes]:
    import base64
    from concurrent.futures import ThreadPoolExecutor

    from haanji.bench_audio import TTS_LANG
    from haanji.lang.registry import sarvam_code
    from haanji.voice.sarvam import BASE, SarvamVoice
    v = SarvamVoice()
    if not v.enabled:
        raise SystemExit("Set SARVAM_API_KEY in .env first.")

    def one(q):
        lang, speaker, text = q
        r = httpx.post(f"{BASE}/text-to-speech", headers={"api-subscription-key": v.key}, timeout=30, json={
            "text": text, "language_code": sarvam_code(TTS_LANG.get(lang, lang)), "model": v.tts_model,
            "speaker": speaker, "speech_sample_rate": RATE, "output_audio_codec": "linear16"})
        r.raise_for_status()
        return cut_silence(base64.b64decode(r.json()["audios"][0]))
    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(one, questions))


async def one_call(url: str, audio: list[bytes], quiet_s: float = 6.0) -> list[dict]:
    """One call that asks each question in turn. Waits for each answer to be sent before asking the next."""
    from websockets.asyncio.client import connect
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{url}/api/calls", json={"customer_index": 0, "visitor": "speedtest0000"})
        r.raise_for_status()
        call = r.json()
    events: list[tuple[float, dict]] = []
    out = []
    async with connect(f"{url.replace('http', 'ws', 1)}/api/calls/{call['call_id']}/stream", max_size=None) as ws:
        await ws.send(json.dumps({"type": "auth", "state": call["state"], "pcm": True}))

        async def listen():
            async for raw in ws:
                e = json.loads(raw)
                events.append((time.perf_counter(), e))
                if e["type"] == "audio":       # say at once that it was played: this caller does not listen to the end
                    await ws.send(json.dumps({"type": "played", "seq": e.get("mark")}))

        async def play(pcm: bytes) -> float:
            """At normal speed, by the clock and not by adding up sleeps. Returns the time of the last sound."""
            size, start = int(RATE * STEP_S) * 2, time.perf_counter()
            for n, i in enumerate(range(0, len(pcm), size), 1):
                await asyncio.sleep(max(0, start + min(n * STEP_S, len(pcm) / 2 / RATE) - time.perf_counter()))
                await ws.send(pcm[i:i + size])
            return time.perf_counter()

        async def silence(until) -> None:
            t = time.perf_counter()
            while time.perf_counter() - t < quiet_s and not until():
                await play(b"\0" * (int(RATE * STEP_S) * 2))
        listener = asyncio.create_task(listen())
        try:
            await silence(lambda: any(e["type"] == "audio" for _, e in events))      # the greeting
            await play(b"\0" * RATE * 3)
            for pcm in audio:
                end = await play(pcm)
                got = lambda kind: next(((t - end) * 1000 for t, e in events if t > end and e["type"] == kind), None)
                await silence(lambda: got("audio") is not None)
                heard = next((e.get("text") for t, e in events if t > end and e["type"] == "heard"), None)
                out.append({"heard": heard, "understood_ms": got("heard"), "first_audio_ms": got("audio")})
                await play(b"\0" * RATE * 3)
            await ws.send(json.dumps({"type": "hangup"}))
        finally:
            listener.cancel()
    return out


def run(url: str, calls: int = 2) -> dict:
    audio = clips()

    async def together():
        return await asyncio.gather(*(one_call(url.rstrip("/"), audio[i % len(audio):] + audio[:i % len(audio)])
                                      for i in range(calls)))
    turns = [t for c in asyncio.run(together()) for t in c]
    ms = sorted(t["first_audio_ms"] for t in turns if t["first_audio_ms"] is not None)
    heard = [t["understood_ms"] for t in turns if t["understood_ms"] is not None]
    return {"questions": len(turns), "answered": len(ms),
            "ms_from_last_sound_to_first_word": {"p50": round(statistics.median(ms)), "p90": round(ms[int(0.9 * (len(ms) - 1))]),
                                                 "fastest": round(ms[0]), "slowest": round(ms[-1])} if ms else None,
            "of_which_waiting_for_the_end_of_speech_p50": round(statistics.median(heard)) if heard else None, "turns": turns}
