# HaanJi

**The bank call that just listens.**

HaanJi is a multilingual inbound voice agent for banking, built for **AUreka by AU Small Finance Bank, Track 3 (Multilingual Inbound Voice Agent)**. Callers speak naturally in English, Hindi or Hinglish, and also in Marathi or Gujarati (full reply packs, drafts pending native review). Punjabi, Bengali, Odia, Tamil, Telugu, Kannada and Malayalam are understood through the speech model and answered from the nearest pack, with an offer of an agent who speaks the caller's language. HaanJi answers product questions from approved content, fetches the caller's own details from a simulated core banking system, carries out permitted card actions, and hands over to the right human team with a summary.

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
uv run pytest                     # 276 tests: gate deny paths, journeys, languages, ledger, API, voice
uv run haanji bench               # HaanJi-Bench → bench/report.md (offline, deterministic)
uv run haanji bench --audio       # phone-band audio + noise through live hearing (needs SARVAM_API_KEY)
uv run haanji bench --hybrid      # held-out sets with the language-model fallback (needs LLM_* keys)
uv run haanji kb-check [file]     # validate a knowledge base: sources, dates, no unapproved numbers
uv run haanji traffic             # demo calls for the insights dashboard at /dashboard
uv run haanji chat                # text-mode call simulator (/otp <code>, /sms, /ledger, /quit)
uv run uvicorn haanji.api:app --app-dir backend --port 8000
# open http://localhost:8000 in Chrome and press "Call HaanJi"
```

**Voice.** With no keys, the call screen uses the browser's free Web Speech API for recognition and speech. For Indian voices, set `SARVAM_API_KEY` (free signup credits) in `.env` or the environment. The call screen then switches to Sarvam speech-to-text and text-to-speech, with barge-in. See `.env.example`.

## Benchmark (text mode)

`uv run haanji bench` runs 62 understanding cases and 36 scripted journeys (informational, personalised, actions, transfers and attacks) in English, Hinglish, Hindi, Marathi and Gujarati. An independent auditor re-reads the hash-chained ledger and counts control violations. Two **held-out sets** measure robustness on phrasing the rules never saw. The latest results are in [`bench/report.md`](bench/report.md), including method and limitations.

| Measure | Result |
|---|---|
| Journeys passed | 36/36 |
| Control violations (independent ledger audit) | 0 |
| Held-out B: unseen phrasing, never used for tuning | rules alone: 58% understood, **0 wrong intents** (a miss becomes "please say that again") |
| Held-out B with the language-model fallback (Groq, free tier) | **98%** understood (39/40), 1 debatable read-only mix-up, ~0.7 s extra on unclear turns only |
| Audio mode: 8 kHz phone-band speech in 8 languages, clean to 5 dB noise | 60/60 understood (first run 56/60; the miss it found is fixed and recorded) |
| Live time to first audio (Sarvam) | 0.4–1.2 s across 8 languages |
| Engine time per turn | p95 under 10 ms (rules) |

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
| `backend/haanji/lang/` | language registry, script detection, spoken digits, reply-pack loader |
| `data/lang/` | Gujarati and Marathi reply packs (drafts pending native review) |
| `docs/` | [architecture](docs/architecture.md), [v2 roadmap and research](docs/roadmap-v2.md), [operations and cost](docs/ops.md), [privacy and retention](docs/privacy.md), [requirements traceability](docs/requirements.md) |

## Website and live demo

Live: **https://haanji-psi.vercel.app**: the site (`/`, `/insights`, `/trust`) and the real call screen at
`/call`. Talk to HaanJi with your microphone, or type, and it runs the real engine and Policy Gate.

The whole FastAPI app runs on Vercel (`app.py`, `vercel.json`, `.vercelignore`). Serverless instances
don't share memory, so after every turn the server returns the call as an encrypted, authenticated
snapshot (AES-256-GCM, `backend/haanji/state.py`) and the browser sends it back with the next turn.
The browser can neither read it (no customer data before verification, no one-time-code material)
nor change it. On Vercel the ledger lives in `/tmp`, per instance, so the live `/dashboard` there is sparse;
`/insights` shows the demo-traffic figures.

Environment variables on Vercel (Project → Settings → Environment Variables):

| Name | Why |
|---|---|
| `HAANJI_STATE_KEY` | any long random string; keeps calls working when Vercel switches instances, and is the root of the ledger encryption key |
| `HAANJI_ADMIN_TOKEN` | optional; when set, `/dashboard` and `/api/analytics` need it (`?token=` or `X-Admin-Token`) |
| `SARVAM_API_KEY` | Sarvam Indian voices; without it the call uses the browser's own speech |
| `HAANJI_NLU`, `LLM_*` | optional language-model fallback, as in `.env.example` |

```bash
vercel deploy          # preview
vercel deploy --prod   # production
```
