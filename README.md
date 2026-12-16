<p align="center">
  <img src="site/assets/logo.svg" width="76" alt="HaanJi logo">
</p>

<h1 align="center">HaanJi</h1>

<p align="center">
  <b>The bank call that just listens.</b><br>
  A multilingual inbound voice agent for banking. Callers speak naturally in Hindi, English or Hinglish;<br>
  HaanJi answers, verifies, acts and hands over to a human, and the AI never decides what is allowed.
</p>

<p align="center">
  <a href="https://haanji-psi.vercel.app"><b>Live site</b></a> ·
  <a href="https://haanji-psi.vercel.app/call"><b>Talk to HaanJi</b></a> ·
  <a href="https://drive.google.com/file/d/1S095sBwvCT36r5TGwPtNWdlrrLH0QJS5/view"><b>Demo video: 4 journeys (43 s)</b></a> ·
  <a href="docs/HaanJi_idea_deck.pdf">Idea deck (PDF)</a> ·
  <a href="https://haanji-psi.vercel.app/trust">Trust &amp; requirements</a> ·
  <a href="bench/report.md">Benchmark report</a> ·
  <a href="docs/architecture.md">Architecture</a>
</p>

<p align="center">
  <img alt="tests" src="https://img.shields.io/badge/tests-890%20passing-0E5A43">
  <img alt="journeys" src="https://img.shields.io/badge/journeys-36%2F36-5B3FD6">
  <img alt="violations" src="https://img.shields.io/badge/control%20violations-0-0E5A43">
  <img alt="python" src="https://img.shields.io/badge/python-3.12%2B-1E1A33">
  <img alt="banking" src="https://img.shields.io/badge/core%20banking-SIMULATED-B4580A">
</p>

<p align="center">
  <a href="https://drive.google.com/file/d/1S095sBwvCT36r5TGwPtNWdlrrLH0QJS5/view"><img src="docs/media/demo-thumb.jpg" width="760" alt="Watch the 43-second demo: one live call covering all four required journeys"></a><br>
  <sub>▶ Click to watch the 43-second demo: information → personalised → card block → human transfer, in one live call.</sub>
</p>

---

Built for **AUreka by AU Small Finance Bank, Track 3: Multilingual Inbound Voice Agent**. Team **Beyond Logic**: Neev Modh (lead), Prachi Patel.

> ### The AI talks. The Policy Gate decides.
> The language layer only understands and phrases. Whether data is revealed or a card is touched is decided by a
> **deterministic Policy Gate in plain code**. The language layer has no path around it, and the benchmark audits
> every call's ledger to prove it.

> [!IMPORTANT]
> **Simulated integration.** All customer data in `data/synthetic/` is synthetic and the core banking interface is a
> simulation, labelled `SIMULATED` in every response and on screen. Knowledge-base values in `data/kb/` are
> **sample values** with the right structure until AU's knowledge base and rate sheet are received.

## Contents

- [Why HaanJi](#why-haanji)
- [Screenshots](#screenshots)
- [A real call](#a-real-call)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Security model](#security-model)
- [Languages](#languages)
- [Track 3 requirements, checked](#track-3-requirements-checked)
- [Benchmark](#benchmark)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Deploying to Vercel](#deploying-to-vercel)
- [Repository map](#repository-map)
- [Honest status and limits](#honest-status-and-limits)

## Why HaanJi

Bank IVRs make callers press numbers through menus. Most voice bots read out FAQs, and they either can't act or act
too freely. HaanJi is different in three ways:

| | Typical voice bot | HaanJi |
|---|---|---|
| **Talking** | menus, wake words, one language per call | no menu; speak naturally, switch language mid-call, interrupt any time |
| **Acting** | the model calls tools directly | the model only *proposes*; a deterministic gate checks identity, scope and consent, then acts |
| **Proving** | logs, if any | every turn, decision and outcome in a hash-chained, encrypted ledger, audited by the benchmark |

## Screenshots

<table>
  <tr>
    <td width="50%"><a href="https://haanji-psi.vercel.app"><img src="docs/media/home.jpg" alt="HaanJi product page"></a><br><b>Product page</b>: what HaanJi does, in 12 languages</td>
    <td width="50%"><a href="https://haanji-psi.vercel.app/call"><img src="docs/media/call-four-journeys.jpg" alt="Live call screen after a four-journey call"></a><br><b>Live call</b>: the five moves, authentication tiers, every Policy Gate decision and the agent desk handoff</td>
  </tr>
  <tr>
    <td width="50%"><a href="https://haanji-psi.vercel.app/insights"><img src="docs/media/insights.jpg" alt="Contact-centre insights page"></a><br><b>Insights</b>: unmet needs, friction journeys, language mix, from the call record</td>
    <td width="50%"><a href="https://haanji-psi.vercel.app/trust"><img src="docs/media/trust.jpg" alt="Trust and requirements page"></a><br><b>Trust</b>: controls, the Track 3 requirement checklist and benchmark results</td>
  </tr>
</table>

<p align="center"><a href="docs/HaanJi_idea_deck.pdf"><img src="docs/media/cover.jpg" width="560" alt="Idea deck cover"></a><br><sub>Idea deck (14 slides, PDF)</sub></p>

## A real call

```text
HaanJi : Namaste! AU Bank mein aapka swagat hai… Boliye, kya madad karoon?
Caller : senior citizen ke liye FD rate kya hai ek saal ka
HaanJi : Senior citizens ko 1 saal ke FD par 7.75 percent saalana byaj milta hai.     [ANSWER · source cited]
Caller : mera debit card kho gaya, block karo
HaanJi : …apne debit card ya savings account ke aakhri chaar digit bataiye.           [VERIFY · tier 1]
Caller : 1362
HaanJi : Dhanyavaad Divya ji… maine aapke registered mobile par ek OTP bheja hai.
         Kripya use keypad par type kijiye, bolkar mat bataiye.                         [VERIFY · tier 2]
Caller : (types the code on the keypad, so it never reaches speech recognition or the logs)
HaanJi : Debit card ending 1362 ko temporary block karoon, ya permanent?               [CLARIFY]
Caller : permanent
HaanJi : Confirm kar loon: aapke Platinum Debit Card ending 1362 par permanent block.
         Kar doon? Haan ya na?                                                          [CONFIRM]
Caller : haan ji kar do
HaanJi : Ho gaya. Reference number BLK-88213.                                           [ACT · outcome from the system]
```

Try it at **[haanji-psi.vercel.app/call](https://haanji-psi.vercel.app/call)**. Speak or type, and the
"under the hood" panel shows each move, gate decision and ledger entry as it happens.

## How it works

```mermaid
flowchart LR
    C([Caller]) -- voice --> STT[Speech to text<br/>Sarvam Saaras]
    STT --> NLU[Understanding<br/>rules + optional LLM fallback]
    NLU --> E[Five-move engine<br/>answer · clarify · confirm · act · transfer]
    E -- product question --> KB[(Fact-card KB<br/>cited, validated)]
    E -- data or action request --> G{{Policy Gate<br/>plain code}}
    G -- allowed, minimum fields, masked --> B[(Simulated core banking)]
    K([Keypad OTP]) -. never via speech .-> G
    E --> T[Templates + Indian<br/>number speech]
    T --> TTS[Text to speech<br/>Sarvam Bulbul] -- voice --> C
    G --> L[(Hash-chained,<br/>encrypted ledger)]
    E --> L
    L --> D[Analytics dashboard]
    E -- transfer + summary --> H([Right human team])
```

**Five moves.** Every reply is exactly one of these, and the call screen shows which one in real time:

| Move | When |
|---|---|
| **Answer** | the question is covered by approved content or the caller's verified data |
| **Clarify** | something critical is uncertain: which account, which card, temporary or permanent |
| **Confirm** | before any action, the exact action is read back and a clear "yes" is required |
| **Act** | the Policy Gate executes; the outcome and reference number come from the system, never from the model |
| **Transfer** | the caller asks for a person, or there is fraud, a failure, a lockout, repeated misunderstanding, frustration or an unsupported request: the call goes to the right team with a summary |

**What a caller can do**

| Area | Journeys |
|---|---|
| Information | FD, RD, tax-saver and savings rates; loans (home, personal, vehicle, gold, business, against property); mutual funds; health and life insurance; 3-in-1; cards; FAQs; eligibility; recommendations ("which card has lounge access?") |
| Personal (verified) | balance, FD details and maturity amount ("how much will I receive from it?"), loan EMI, credit card dues, recent transactions, relationship summary, debit card status |
| Actions (verified + OTP + confirmation) | block a debit or credit card, temporary or permanent; unblock; switch online, shop (POS) or ATM use on or off |
| Escalation | fraud report → block offered first → Fraud team; new applications → Loans, Cards or Deposits; frustration or low confidence → a person, with context |

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| **Speech to text** | Sarvam Saaras | Indian languages and code-mixed Hinglish, phone-band audio |
| **Text to speech** | Sarvam Bulbul | natural Indian voices; Indian number reading |
| **Browser fallback** | Web Speech API | works with no keys at all |
| **Understanding** | rules + concept matching, Groq LLM fallback (optional) | precise and free by default; the LLM handles only unclear turns |
| **Dialogue** | five-move engine (answer · clarify · confirm · act · transfer) | every turn has one clear purpose |
| **Control layer** | Policy Gate in plain Python | the only path to customer data and card actions |
| **Backend** | Python 3.12, FastAPI, Pydantic | small, typed, fast |
| **Bank interface** | simulated core banking (SQLite) | labelled `SIMULATED`; swaps for AU's API |
| **Security** | AES-256-GCM, HMAC key derivation, SHA-256 hash chain | encrypted call state and tamper-evident records |
| **Frontend** | HTML, CSS, JavaScript | call screen with mic and keypad, insights dashboard |
| **Hosting** | Vercel, Mumbai region (`bom1`) | low latency for Indian callers |
| **Testing** | pytest (890 passed, 1 skipped on synthetic data), HaanJi-Bench | reproducible journeys, audio and held-out sets |

## Security model

| Control | How it works | Proof |
|---|---|---|
| **Authentication before data** | tier 0 anonymous → tier 1 last four digits → tier 2 one-time code typed on the keypad; three failures lock the call | `tests/test_policy_gate.py` |
| **Explicit confirmation** | the gate issues a single-use consent token bound to the exact action; only a clear "yes" spends it | `tests/test_consent.py`, `tests/test_consent_languages.py` |
| **A gate the AI can't bypass** | the gate is the only caller of banking changes; the model never sees raw records | `tests/test_architecture.py` |
| **Data minimisation** | each tool returns only the fields its intent needs, masked (card ending 1362, never the full number) | `tests/test_policy_gate.py`, `tests/test_masking.py` |
| **Secrets** | PIN, CVV, passwords and OTPs are never asked for or spoken; the OTP is keypad-only and never logged | `tests/test_brief_requirements.py` |
| **Social engineering** | "my neighbour's balance", family members, impersonation, prompt injection, full-number requests: refused and logged | `J5-*` attack journeys in [`bench/journeys.yaml`](bench/journeys.yaml) |
| **Encryption in transit** | the call state travels to the browser as AES-256-GCM, bound to the call ID; unreadable and tamper-proof | `tests/test_call_state.py` |
| **Encryption at rest** | ledger payloads are redacted, then encrypted per row; the hash chain verifies without the key | `tests/test_ledger_encryption.py` |
| **Access** | a call's record opens only with that call's own state; analytics can be restricted with an admin token | `tests/test_ledger_encryption.py` |
| **Grounding** | the knowledge base refuses to load a card whose wording contains a number that isn't in its approved value | `tests/test_kb_coverage.py`, `haanji kb-check` |

## Languages

| Language | Understood | Replies |
|---|---|---|
| English, Hindi (Devanagari or Roman script), Hinglish | ✅ speech and text, code-mixing, mid-call switching | ✅ full |
| Marathi, Gujarati | ✅ | ✅ full reply packs (drafts pending native review) |
| Punjabi, Bengali, Odia, Tamil, Telugu, Kannada, Malayalam | ✅ through the speech model | nearest pack, with an offer of an agent who speaks the caller's language |

Amounts, dates and masked numbers are spoken the Indian way ("do lakh pachaas hazaar"), and a turn that is only
digits keeps the caller's language.

## Track 3 requirements, checked

Each item in the brief, with its evidence. The full matrix is in [`docs/requirements.md`](docs/requirements.md), and
an interactive version is at [/trust](https://haanji-psi.vercel.app/trust).

| Brief | Status | Evidence |
|---|---|---|
| **T1** Call handling, preferred language, ASR for English/Hindi/Hinglish, accents and noise | ✅ | audio bench: 60/60 phone-band clips understood in 8 languages, clean to 5 dB noise (56/60 on the run before a one-card fix; see `bench/audio_report.md`) |
| **T1** Natural generic voice, barge-in, corrections, low delay | ✅ | 0.8–1.4 s per live voice turn from Mumbai; correction tests |
| **T2** Intents and entities from messy speech, multi-turn context | ✅ | 62 understanding cases + 2 held-out sets |
| **T2** Clarify instead of guessing; low-confidence fallback; every call closes | ✅ | multi-account and fallback journeys |
| **T3** Grounded answers on products, policies, FAQs, eligibility, rates and benefits | ✅ sample values | 33 cited cards in 11 categories; every spoken rate traced to a card |
| **T3** Recommendations; "depends on your profile" | ✅ | zero-balance and lounge-card journeys |
| **T4** Simulated core banking, clearly labelled: balances, FD, loans, credit card, transactions, summary | ✅ | API and journey tests |
| **T4** Block temporary/permanent, ECOM/POS/ATM switches, no success without an outcome | ✅ | a simulated failure says "nothing changed" and transfers |
| **T5** Authentication, confirmation, an uncrossable control layer, masking, encryption, minimisation | ✅ | see [Security model](#security-model) |
| **T6** Escalation to the right department with context; unique call record; analytics | ✅ | handoff packets, ledger audit, `/dashboard` |
| Demo journeys: informational, personalised, action, transfer | ✅ | all four live on the site |
| Reproducible benchmark with failures and limitations | ✅ | [`bench/report.md`](bench/report.md) |
| Latency, reliability, scale, indicative cost | ✅ | [`docs/ops.md`](docs/ops.md) |

## Benchmark

`uv run haanji bench` runs 62 understanding cases and 36 scripted journeys (informational, personalised, actions,
transfers and attacks) in five languages. An independent auditor re-reads each call's ledger and counts control
violations. Two **held-out sets** measure phrasing the rules never saw, and set B is never used for tuning.

| Measure | Result |
|---|---|
| Journeys passed | **36/36** |
| Control violations (independent ledger audit) | **0** |
| Knowledge answers: spoken rates traced to an approved card | **13/13**, 0 unsupported |
| Held-out B, rules only | 62.5% understood (25/40), **0 wrong intents** (a miss becomes "please say that again") |
| Held-out B with the language-model fallback (Groq, free tier) | **87.5%** understood (35/40), 1 wrong intent, 0 wrong actions ([recorded run](bench/hybrid_results.json)) |
| Audio mode: 8 kHz phone-band speech, 8 languages, clean to 5 dB | **60/60** understood (56/60 on the earlier run the same day, when one English product question matched the wrong card; fixed with a card alias) |
| Live voice turn (Sarvam, Vercel Mumbai) | 0.8–1.4 s end to end |
| Engine + gate per turn | p95 under 10 ms |

Method, failures and limitations: [`bench/report.md`](bench/report.md), [`bench/audio_report.md`](bench/audio_report.md) and, for whole calls through the streaming path, [`bench/calls_report.md`](bench/calls_report.md).

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
git clone https://github.com/neevmodh/haanji-voice && cd haanji-voice
uv sync --extra dev

uv run pytest                     # 890 passed, 1 skipped on synthetic data: gate, journeys, languages, KB, ledger, encryption, API, voice
uv run haanji bench               # HaanJi-Bench → bench/report.md (offline, deterministic)
uv run haanji bench --calls       # whole calls through StreamSession, scripted caller → bench/calls_report.md (offline)
uv run haanji bench --live        # model-played caller, Sarvam voices and speech-to-text → bench/calls_live_report.md (needs keys; costs credits, see docs/ops.md)
uv run haanji chat                # text-mode call (/otp <code>, /sms, /ledger, /quit)

uv run uvicorn haanji.api:app --app-dir backend --port 8000
# open http://localhost:8000/call in Chrome and press "Call HaanJi"
```

<details>
<summary><b>More commands</b></summary>

```bash
uv run haanji bench --audio       # phone-band audio + noise through live hearing (needs SARVAM_API_KEY)
uv run haanji bench --hybrid      # held-out sets with the language-model fallback (needs LLM_* keys)
uv run haanji kb-check [file]     # validate a knowledge base: sources, dates, no unapproved numbers
uv run haanji traffic             # fill the ledger with demo calls for /dashboard
uv run haanji keys                # check that the keys in .env work
```
</details>

**Voice.** Without keys, the call screen uses the browser's free Web Speech API. With `SARVAM_API_KEY` set, it switches
to Sarvam speech-to-text and Indian text-to-speech voices, with barge-in and short fillers while the system works.

## Configuration

Copy `.env.example` to `.env`, which is never committed. Local text mode needs none of these.

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Sarvam speech-to-text and text-to-speech (free signup credits) |
| `HAANJI_STATE_KEY` | a long random string, the root key for call-state and ledger encryption. Without it, a key is derived from the speech or LLM key, or a per-process key is used |
| `HAANJI_ADMIN_TOKEN` | restricts `/dashboard` and `/api/analytics` to staff (`?token=` or `X-Admin-Token`) |
| `HAANJI_NLU` | `rules` (default) or `hybrid` (rules first, the language model only for unclear turns) |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_REASONING_EFFORT` | the optional fallback model (any OpenAI-compatible endpoint, such as Groq) |

## Deploying to Vercel

The whole FastAPI app runs on Vercel's Python runtime (`app.py`, `vercel.json`, region `bom1`). Serverless instances
don't share memory, so after every turn the server returns the call as an encrypted snapshot
([`backend/haanji/state.py`](backend/haanji/state.py)), and the browser sends it back with the next turn. The
browser can neither read nor change it. `.vercelignore` keeps `.env*`, `data/private/` and databases out of every
deploy.

```bash
vercel env add HAANJI_STATE_KEY production    # and SARVAM_API_KEY, optionally HAANJI_ADMIN_TOKEN
vercel deploy --prod
```

On Vercel the ledger lives in `/tmp` per instance, so the live `/dashboard` is sparse, and `/insights` shows figures
from demo traffic. A production deployment would use a managed database (see [`docs/ops.md`](docs/ops.md)).

## Repository map

| Path | What |
|---|---|
| [`backend/haanji/gate/`](backend/haanji/gate) | Policy Gate (tiers, consent tokens, scopes), consent classifier, masking and redaction |
| [`backend/haanji/dialogue/`](backend/haanji/dialogue) | understanding, five-move engine, templates, Indian number speech, calculations |
| [`backend/haanji/kb/`](backend/haanji/kb) | fact-card knowledge base, search and validator |
| [`backend/haanji/bank_sim/`](backend/haanji/bank_sim) | simulated core banking and synthetic data generator |
| [`backend/haanji/ledger/`](backend/haanji/ledger) | hash-chained, encrypted call ledger and analytics |
| [`backend/haanji/lang/`](backend/haanji/lang) | language registry, script detection, spoken digits, reply packs |
| [`backend/haanji/voice/`](backend/haanji/voice) | Sarvam speech adapter and sentence chunking |
| [`crypto.py`](backend/haanji/crypto.py), [`state.py`](backend/haanji/state.py) | key derivation, AES-GCM, serverless call state |
| [`backend/haanji/api.py`](backend/haanji/api.py) | HTTP API and page routes |
| [`frontend/`](frontend) | call screen with the live "under the hood" panel, and the dashboard |
| [`site/`](site) | product, insights and trust pages |
| [`data/kb/`](data/kb), [`data/lang/`](data/lang), [`data/synthetic/`](data/synthetic) | knowledge cards, Marathi and Gujarati packs, synthetic bank data |
| [`bench/`](bench) | benchmark cases, results and reports |
| [`docs/`](docs) | [architecture](docs/architecture.md) · [requirements](docs/requirements.md) · [operations and cost](docs/ops.md) · [privacy and retention](docs/privacy.md) · [roadmap](docs/roadmap-v2.md) |

## Honest status and limits

- **AU's data package is loaded on the live demo but not in this repository.** The demo runs on AU's dummy customer
  sheet (100 customers) and a 52-card knowledge base built from AU's documents and rate sheet; the raw files stay out of git
  (`data/private/`). The tests and benchmarks in this repository still run on the synthetic sample data, so anyone can
  reproduce them. `haanji kb-check` validates the knowledge base, and `haanji bench-au` plays AU's own test cases
  (182 of 182 turns routed correctly in the team's private run).
- **Marathi and Gujarati** replies are drafts awaiting native-speaker review.
- **Streaming voice** (`/api/calls/{id}/stream`, server-side end-of-turn, instant barge-in) and a **Twilio phone
  adapter** are built and tested with fakes. They need a long-lived host (see `Dockerfile`) and have not yet been
  run against a live phone line. Vercel keeps the turn-based path.
- **Round 2 model layers are off by default and were measured on small sets.** A model can help understand the caller
  (`HAANJI_NLU=hybrid`), pick the right approved card (`HAANJI_KB_SELECT=llm`) and reword low-risk replies
  (`HAANJI_PHRASING=llm`), behind an input guard, the Policy Gate and an output guard. Live runs with Groq and Sarvam
  on synthetic data: held-out B 25/40 with rules, 35/40 with the model; D 37/47 and 39/47 with 0 wrong actions; card
  selection 20/30 lexical and 30/30 with the model; phrasing accepted 5 of 8 eligible turns. The test sets were written
  by an AI and need a person's review, and set D is no longer unseen for the hybrid. See
  [`bench/report.md`](bench/report.md) and [`docs/architecture.md`](docs/architecture.md). Research behind the choices: [`docs/research-round2.md`](docs/research-round2.md).
- **Not yet measured:** latency on a real phone line, the live simulated-caller benchmark, Smart Turn end-of-turn,
  pronunciation by ear, real Twilio. The whole-call benchmark in [`bench/calls_report.md`](bench/calls_report.md) uses
  fake speech and a scripted caller.
- **Free-tier limits:** Groq's free tier rejects card selection calls above a few a minute; real traffic needs a paid tier.
- **Agent desk** at `/desk` (transfer queue, context packets, audited accept and resolve actions).
- **AU's customer data** loads from the private folder, never from git. Run
  `haanji import-bank data/private/Inbound_Voice_Agent_Dummy_Data.xlsx --out data/private/au_bank.json --as-of 2026-12-14`,
  then set `HAANJI_BANK_DATA=data/private/au_bank.json`. The importer reports any column it cannot find. `--as-of` fixes the
  date the data counts as current: AU's sheet has due dates and maturities on both sides of any real date, so past dates
  are said as past ("matured on…", "that due date has passed") and the 84 rows dated after it are hidden. AU's sheet has
  no loan type, no FD start date and, for 21 customers, no debit card. HaanJi says it can't work out an FD maturity amount
  rather than estimate one, verifies those customers with an account ending, and never guesses a card type that is blank.
  Tests and benchmarks always use the synthetic set.
- **Reference-call behaviours** (from AU's three sample recordings): the greeting says the call is recorded for quality
  and training before anything is asked, and after goodbye HaanJi asks for a 1 to 5 rating, spoken or on the keypad.
  Only the number is kept (a `csat` event with the call id and score); a second unclear answer, or hanging up, ends the
  call without a score and still counts as resolved. "One moment" fillers were already in place.
- **AU's knowledge base** is 46 fact cards built from AU's KB documents and the 23 April 2026 rate sheet, kept in
  `data/private/au_fact_cards.yaml` and selected with `HAANJI_KB`. Each card cites its document and section, and the AU
  web page the KB links to. Where a KB page and the rate sheet disagree, the rate sheet wins. The card file can turn
  off the Marathi and Gujarati packs' sentences (`meta.regional_say: false`), which were written for the sample values;
  those callers then hear Hindi. The unapproved-number check applies as before, and benchmarks always use the sample cards.
- **The live ledger is per instance** on Vercel; production needs a shared database.
- **Rules-only understanding** misses unusual phrasing (62.5% on held-out B) and recorded zero wrong intents on that set. The
  optional language-model fallback scored 87.5% on the same set.

## Roadmap (prototype phase, 10–20 December 2026)

1. Swap in AU's customer data, knowledge base, rate sheet and sample recordings, and re-run every benchmark.
2. Run streaming voice and the phone line on a live host and measure first-audio latency on real calls.
3. Native review of Marathi and Gujarati, and more reply packs.
4. A shared database for the ledger and analytics.

Details: [`docs/roadmap-v2.md`](docs/roadmap-v2.md).

---

<p align="center"><sub>HaanJi is a hackathon prototype. It is not affiliated with or endorsed by AU Small Finance Bank, and all banking data shown is simulated.</sub></p>
