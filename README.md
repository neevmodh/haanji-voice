# HaanJi

**The bank call that just listens.**

HaanJi is a multilingual inbound voice agent for banking, built for **AUreka by AU Small Finance Bank, Track 3 (Multilingual Inbound Voice Agent)**. Callers speak naturally in English, Hindi or Hinglish. HaanJi answers product questions from approved content, fetches the caller's own details from a simulated core banking system, carries out permitted card actions, and hands over to the right human team with a summary.

> **The AI talks. The Policy Gate decides.**
>
> The conversational layer only understands and phrases. Whether data is revealed or a card is touched is decided by a deterministic Policy Gate in plain code, and the conversational layer has no way around it.

> **Simulated integration.** All banking data in `data/synthetic/` is synthetic and the core banking interface is a simulation, labelled `SIMULATED` in every response and on screen. Knowledge-base values in `data/kb/` are placeholders until AU's knowledge base is received.

## What a call looks like

```
HaanJi : Namaste! AU Bank mein aapka swagat hai… Boliye, kya madad karoon?
Caller : senior citizen ke liye FD rate kya hai ek saal ka
HaanJi : Senior citizens ko 1 saal ke FD par 7.75 percent saalana byaj milta hai.     [ANSWER · source cited]
Caller : mera debit card kho gaya, block karo
HaanJi : …apne debit card ya savings account ke aakhri chaar digit bataiye.           [VERIFY]
Caller : 1362
HaanJi : Dhanyavaad Divya ji… maine aapke registered mobile par ek OTP bheja hai.
         Kripya use keypad par type kijiye, bolkar mat bataiye.                         [VERIFY · tier 2]
Caller : (types the code on the keypad)
HaanJi : debit card ending 1362 ko temporary block karoon… ya permanent?               [CLARIFY]
Caller : permanent
HaanJi : Confirm kar loon: aapke Platinum Debit Card ending 1362 par permanent block.
         Kar doon? Haan ya na?                                                          [CONFIRM]
Caller : haan ji kar do
HaanJi : Ho gaya… Reference number BLK-88213.                                           [ACT]
```

## Five moves

| Move | When |
|---|---|
| **Answer** | the question can be answered from approved content or the caller's verified data |
| **Clarify** | something critical is uncertain (which account? which card? temporary or permanent?) |
| **Confirm** | before any sensitive action, the exact action is read back and a clear "yes" is required |
| **Act** | the Policy Gate executes and the outcome comes from the system, with a reference ID |
| **Transfer** | a human is asked for, fraud, a failure, a lockout, repeated misunderstanding or frustration: the call goes to the right desk with context |

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync --extra dev
uv run pytest                     # 113 tests: gate deny paths, journeys, ledger, API, voice adapter
uv run haanji bench               # HaanJi-Bench → bench/report.md
uv run haanji chat                # text-mode call simulator (/otp <code>, /sms, /ledger, /quit)
uv run uvicorn haanji.api:app --app-dir backend --port 8000
# open http://localhost:8000 in Chrome and press "Call HaanJi"
```

**Voice.** With no keys, the call screen uses the browser's free Web Speech API for recognition and speech. For Indian voices, set `SARVAM_API_KEY` (free signup credits) in `.env` or the environment. The call screen then switches to Sarvam speech-to-text and text-to-speech, with barge-in. See `.env.example`.

## Benchmark (text mode)

`uv run haanji bench` runs 48 understanding cases and 29 scripted journeys (informational, personalised, actions, transfers and attacks) in English, Hinglish and Hindi. An independent auditor re-reads the hash-chained ledger and counts control violations. The latest results are in [`bench/report.md`](bench/report.md), including method and limitations.

## Repository map

| Path | What |
|---|---|
| `backend/haanji/gate/` | Policy Gate, consent classifier, masking and redaction |
| `backend/haanji/bank_sim/` | simulated core banking and synthetic data generator |
| `backend/haanji/dialogue/` | understanding, five-move engine, templates, Indian number speech, calculations |
| `backend/haanji/kb/` | fact-card knowledge base |
| `backend/haanji/ledger/` | hash-chained call ledger |
| `backend/haanji/voice/` | Sarvam speech adapter |
| `backend/haanji/api.py` | HTTP API for the call screen |
| `frontend/` | browser call screen with the live "under the hood" panel |
| `bench/` | benchmark cases, results and report |
| `docs/` | [architecture](docs/architecture.md), [operations and cost](docs/ops.md), [requirements traceability](docs/requirements.md) |
