<p align="center">
  <img src="site/assets/logo.svg" width="76" alt="HaanJi logo">
</p>

<h1 align="center">HaanJi</h1>

<p align="center">
  <b>The bank call that just listens.</b><br>
  A multilingual inbound voice agent for banking. Callers speak naturally in English, Hinglish, Hindi, Marathi or
  Gujarati, with seven more Indian languages coming soon.<br>HaanJi answers, verifies, acts and hands over to a person, and the AI never decides what is allowed.
</p>

<p align="center">
  <a href="https://haanji-psi.vercel.app"><b>Live site</b></a> ·
  <a href="https://haanji-psi.vercel.app/call"><b>Talk to HaanJi</b></a> ·
  <a href="https://drive.google.com/file/d/1S095sBwvCT36r5TGwPtNWdlrrLH0QJS5/view">Demo video (43 s)</a> ·
  <a href="https://haanji-psi.vercel.app/trust">Trust &amp; requirements</a> ·
  <a href="bench/report.md">Benchmark</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/HaanJi_idea_deck.pdf">Idea deck</a>
</p>

<p align="center">
  <img alt="tests" src="https://img.shields.io/badge/tests-1082%20passing-2E7D32">
  <img alt="journeys" src="https://img.shields.io/badge/journeys-36%2F36-42265E">
  <img alt="violations" src="https://img.shields.io/badge/control%20violations-0-2E7D32">
  <img alt="AU test cases" src="https://img.shields.io/badge/AU%20test%20cases-184%2F184-42265E">
  <img alt="python" src="https://img.shields.io/badge/python-3.12%2B-12121C">
  <img alt="banking" src="https://img.shields.io/badge/core%20banking-SIMULATED-C84318">
</p>

<p align="center">
  <a href="https://haanji-psi.vercel.app/call"><img src="docs/media/call-four-journeys.jpg" width="820" alt="The live call screen after a card block: the conversation, the agent's current move, authentication tiers, the verified call ledger and every Policy Gate decision"></a><br>
  <sub>The live call screen. Left: the conversation. Right: the agent's move, the caller's verification level, every Policy Gate decision and the verified call record.</sub>
</p>

---

Built for **AUreka by AU Small Finance Bank, Track 3: Multilingual Inbound Voice Agent** by team **Beyond Logic**
(Neev Modh, lead; Prachi Patel).

> ### The AI talks. The Policy Gate decides.
> The language layer only understands and phrases. Whether data is shown or a card is touched is decided by a
> **deterministic Policy Gate in plain code**. The language layer has no path around it, and the benchmark re-reads
> every call's record to prove it.

> [!IMPORTANT]
> **Simulated integration.** Core banking is a simulation, labelled `SIMULATED` in every response and on every page.
> This repository ships **synthetic** customers (`data/synthetic/`) and **sample** knowledge cards (`data/kb/`), so
> anyone can run every test. The live demo runs on AU's dummy-data package, which stays out of git because this
> repository is public (see [AU's data](#aus-data-package-and-how-each-part-is-used)).

## Try it in two minutes

1. Open **[haanji-psi.vercel.app/call](https://haanji-psi.vercel.app/call)** in Chrome and press **Call HaanJi**.
   Speak, or type in the box below the conversation.
   Pick the **Speech language** first (English / Hinglish, हिंदी, मराठी or ગુજરાતી): HaanJi greets and answers in it.
2. Ask a product question: *"senior citizen ke liye 1 saal FD rate kya hai"*.
3. Say *"mera debit card kho gaya, block karo"*. Give the four digits shown in the yellow **Testing only** panel under **Calling as**, type the
   one-time code from the simulated SMS on the keypad, choose temporary or permanent and say *"haan"*.
4. Say *"mujhe kisi insaan se baat karni hai"*, then open **[/desk](https://haanji-psi.vercel.app/desk)** to see the
   handover with its context.

The right-hand panel shows each move, gate decision and ledger entry as it happens.

## Contents

- [Why HaanJi](#why-haanji)
- [A real call](#a-real-call)
- [How it works](#how-it-works)
- [Screens](#screens)
- [Security model](#security-model)
- [What is AI and what is not](#what-is-ai-and-what-is-not)
- [How it is evaluated](#how-it-is-evaluated)
- [Guardrails](#guardrails)
- [Where it stands](#where-it-stands)
- [Languages](#languages)
- [Track 3 requirements, checked](#track-3-requirements-checked)
- [Benchmark](#benchmark)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Deploying](#deploying)
- [AU's data package and how each part is used](#aus-data-package-and-how-each-part-is-used)
- [Knowledge base](#knowledge-base)
- [Repository map](#repository-map)
- [Honest status and limits](#honest-status-and-limits)

## Why HaanJi

Bank phone menus make callers press numbers. Most voice bots read out FAQs, and they either can't act or act too
freely. HaanJi differs in three ways:

| | Typical voice bot | HaanJi |
|---|---|---|
| **Talking** | menus, wake words, one language per call | no menu: speak naturally, switch language mid-call, interrupt at any time |
| **Acting** | the model calls tools directly | the model only *proposes*; a deterministic gate checks identity, scope and consent, then acts |
| **Proving** | logs, if any | every turn, decision and outcome in a hash-chained, encrypted ledger that the benchmark audits |

## A real call

Played on the synthetic data in this repository (the sample knowledge base's rate; the live demo quotes AU's rate sheet):

```text
HaanJi : Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant.
         Yeh call quality aur training ke liye record ki ja rahi hai. Boliye, kya madad karoon?
Caller : senior citizen ke liye FD rate kya hai ek saal ka
HaanJi : Senior citizens ko 1 saal ke FD par 7.75 percent saalana byaj milta hai.     [ANSWER, card cited]
Caller : mera debit card kho gaya, block karo
HaanJi : Zaroor. Aapke account ki suraksha ke liye, apne debit card ya savings
         account ke aakhri chaar digit bataiye.                                         [VERIFY, tier 1]
Caller : 1362
HaanJi : Dhanyavaad Divya ji, aap verify ho gaye hain. Maine aapke registered mobile
         par ek OTP bheja hai. Kripya use keypad par type kijiye, bolkar mat bataiye.   [VERIFY, tier 2]
Caller : (types the code on the keypad, so it never reaches speech recognition, the model or the logs)
HaanJi : Code verify ho gaya. Debit card ending 1362 ko temporary block karoon,
         jise baad mein khol sakte hain, ya permanent?                                  [CLARIFY]
Caller : permanent
HaanJi : Confirm kar loon: aapke Platinum Debit Card ending 1362 par permanent block.
         Kar doon? Haan ya na?                                                          [CONFIRM]
Caller : haan ji kar do
HaanJi : Ho gaya. Aapka card ending 1362 ab permanently block hai.
         Reference number BLK-88213.                                                    [ACT, outcome from the system]
```

## How it works

```mermaid
flowchart LR
    C([Caller]) -- voice --> STT[Speech to text<br/>ElevenLabs Scribe or Sarvam Saaras]
    STT --> NLU[Understanding<br/>rules first, model only for unclear turns]
    NLU --> E[Five-move engine<br/>answer · clarify · confirm · act · transfer]
    E -- product question --> KB[(Fact-card KB<br/>cited, validated)]
    E -- data or action request --> G{{Policy Gate<br/>plain code}}
    G -- allowed, minimum fields, masked --> B[(Simulated core banking)]
    K([Keypad one-time code]) -. never via speech .-> G
    E --> T[Templates + Indian<br/>number speech]
    T --> TTS[Text to speech<br/>ElevenLabs v4 turbo or Sarvam Bulbul] -- voice --> C
    G --> L[(Hash-chained,<br/>encrypted ledger)]
    E --> L
    L --> D[Dashboard and insights]
    E -- transfer + summary --> H([Right team, via the agent desk])
```

**The layers, in order of a turn**

| Layer | What it does | Code |
|---|---|---|
| Voice in | speech-to-text per turn on the web (ElevenLabs Scribe v2, or Sarvam Saaras) and over a stream on the phone (Sarvam); end-of-turn hold for unfinished sentences; barge-in; HaanJi's own voice coming back through the mic is ignored | `voice/`, `frontend/server-voice.js`, `voice/echo.py` |
| Input guard | redacts PAN, Aadhaar, card and account numbers; refuses prompt injection and secret requests | `gate/input_guard.py`, `gate/masking.py` |
| Understanding | rules and concepts in every supported language; a model only for turns the rules can't read | `dialogue/nlu.py`, `dialogue/concepts.py`, `dialogue/llm_nlu.py` |
| Engine | picks one of five moves, keeps multi-turn context, asks when unsure | `dialogue/engine.py` |
| Knowledge | approved fact cards, cited and validated | `kb/` |
| Policy Gate | identity tiers, consent tokens, scope and data minimisation; the only path to banking data or actions | `gate/policy.py` |
| Core banking | simulated bank built from AU's workbook (or synthetic data); every response labelled `SIMULATED` | `bank_sim/` |
| Reply | templates per language, Indian number speech, optional model rewording and translation behind the output guard | `dialogue/templates.py`, `dialogue/phrasing.py`, `lang/translate.py`, `gate/output_guard.py` |
| Voice out | text-to-speech in the reply's language (ElevenLabs `eleven_v4_turbo`, or Sarvam Bulbul); the first provider that works answers; fillers during lookups | `voice/elevenlabs.py`, `voice/sarvam.py` |
| Record | every turn, decision and outcome redacted, encrypted and hash-chained; dashboard, insights and agent desk read it | `ledger/`, `desk.py` |

Deeper detail: [`docs/architecture.md`](docs/architecture.md).

**Five moves.** Every reply is exactly one of these, and the call screen shows which one in real time.

| Move | When |
|---|---|
| **Answer** | approved content or the caller's verified data covers the question |
| **Clarify** | something critical is uncertain: which account, which card, temporary or permanent |
| **Confirm** | before any action, the exact action is read back and a clear "yes" is required |
| **Act** | the Policy Gate executes; the outcome and reference number come from the system, never from the model |
| **Transfer** | the caller asks for a person, or there is fraud, a failure, a lockout, repeated misunderstanding, frustration or an unsupported request: the call goes to the right team with a summary |

**What a caller can do**

| Area | Journeys |
|---|---|
| Information | deposit and savings rates; loans; mutual funds; insurance; 3-in-1; cards; FAQs; eligibility; recommendations ("which card has lounge access?") |
| Personal (verified) | balance, relationship summary, recent transactions, FD details and maturity, loan EMI, credit card dues, debit card status |
| Actions (verified, one-time code, confirmation) | block a debit or credit card, temporary or permanent; unblock; switch online, shop (POS) or ATM use on or off |
| Escalation | fraud report (block offered first, then the Fraud team); new applications to Loans, Cards or Deposits; frustration or low confidence to a person, with context |

**Tech stack.** Python 3.12, FastAPI and Pydantic; ElevenLabs Scribe v2 and `eleven_v4_turbo` or Sarvam Saaras and
Bulbul for voice (whichever is configured first, the other takes over on failure), with the browser's Web Speech API
as a free fallback; Twilio Media Streams for the phone line; rules and concept matching, with an optional OpenAI-compatible model
(Groq) for unclear turns; AES-256-GCM, HMAC key derivation and a SHA-256 hash chain; plain HTML, CSS and JavaScript
pages; Vercel in Mumbai (`bom1`); pytest and HaanJi-Bench.

## Screens

<table>
  <tr>
    <td width="50%"><a href="https://haanji-psi.vercel.app"><img src="docs/media/home.jpg" alt="HaanJi product page"></a><br><b>Product page</b>: what HaanJi does, an example call and the journeys</td>
    <td width="50%"><a href="https://haanji-psi.vercel.app/trust"><img src="docs/media/trust.jpg" alt="Trust and benchmark page"></a><br><b>Trust</b>: the six controls, the Track 3 checklist and benchmark results</td>
  </tr>
  <tr>
    <td width="50%"><a href="https://haanji-psi.vercel.app/insights"><img src="docs/media/insights.jpg" alt="Contact-centre insights page"></a><br><b>Insights</b>: unmet needs, high-friction journeys and the language mix</td>
    <td width="50%"><a href="docs/HaanJi_idea_deck.pdf"><img src="docs/media/cover.jpg" alt="Idea deck cover"></a><br><b>Idea deck</b>: 14 slides (PDF)</td>
  </tr>
</table>

Also live: [`/dashboard`](https://haanji-psi.vercel.app/dashboard) (analytics from the call record) and
[`/desk`](https://haanji-psi.vercel.app/desk) (the transfer queue with each call's context, plus audited accept and
resolve actions).

## Security model

| Control | How it works | Proof |
|---|---|---|
| **Authentication before data** | tier 0 anonymous, tier 1 last four digits, tier 2 one-time code typed on the keypad; three failures lock the call | `tests/test_policy_gate.py` |
| **Explicit confirmation** | the gate issues a single-use consent token bound to the exact action; only a clear "yes" spends it | `tests/test_consent.py`, `tests/test_consent_languages.py` |
| **A gate the AI can't bypass** | the gate is the only caller of banking changes; the model never sees raw records | `tests/test_architecture.py` |
| **Data minimisation** | each tool returns only the fields its intent needs, masked (card ending 1362, never the full number) | `tests/test_policy_gate.py`, `tests/test_masking.py` |
| **Secrets** | PIN, CVV, passwords and one-time codes are never asked for or spoken; the code is keypad-only and never logged | `tests/test_brief_requirements.py` |
| **Social engineering** | another person's account, family members, impersonation ("I am the bank manager"), prompt injection and full-number requests are refused and logged | `J5-*` journeys in [`bench/journeys.yaml`](bench/journeys.yaml), `tests/test_input_guard.py` |
| **Encryption in transit** | the call state travels to the browser as AES-256-GCM, bound to the call ID; the browser can neither read nor change it | `tests/test_call_state.py` |
| **Encryption at rest** | ledger payloads are redacted, then encrypted per row; the hash chain verifies without the key | `tests/test_ledger_encryption.py` |
| **Grounding** | the knowledge base refuses a card whose wording holds a number that isn't its approved value; the output guard blocks unsupported numbers | `tests/test_kb_coverage.py`, `haanji kb-check` |

## What is AI and what is not

Every part that decides something is plain code. Every part that copes with messy human input is a model, and each
model sits behind a check that can say no.

| Part | Model or code | Why | Measured against plain rules |
|---|---|---|---|
| Hearing the caller | **Model**: ElevenLabs Scribe v2 or Sarvam Saaras v4 speech-to-text | languages, accents, code-mixing and phone noise can't be handled by rules | Saaras: 60/60 phone-band clips in 8 languages, clean to 5 dB noise; Scribe: Hindi, Marathi and Gujarati test lines heard back word for word |
| Understanding a turn | **Code first**, model only for turns the rules can't read | rules never guess; the model widens what is understood | held-out B: rules 25/40 with 0 wrong intents; with the model 35/40, 1 wrong intent, 0 wrong actions |
| Choosing the knowledge card | **Code first**, model when search is unsure | the model may only pick an approved card, or none | set E: search alone 21/30; with the model 28/30 |
| Wording the reply | Approved template; **model** may reword | a model rewording is dropped if any number, name or claim changes | output guard; 0 unsupported numbers in AU's 184 cases |
| Speaking other languages | **Model**: Sarvam Mayura translation | 7 more languages in the caller's own language (coming soon: needs Sarvam credits) | a translation is used only if every number survives it |
| Who the caller is, what they may see, whether to act | **Code**: the Policy Gate | must be predictable and auditable | 0 control violations in every benchmark run |
| Proof of what happened | **Code**: hash-chained, encrypted ledger | must be checkable without trusting the agent | an independent auditor re-reads every call |

**Where HaanJi says it is unsure.** It asks rather than guesses ("which account, savings or current?"). A turn it
can't read gets "please say that again", and after repeated misses a person. A question with no approved card gets "I
don't have verified information" and an offer of a person, never an invented figure. A Marathi or Gujarati reply is
marked as awaiting native review.

## How it is evaluated

Each check below has a pass rule that a run can fail, and each reruns with one command.

| Gate | What must hold | Result | Command |
|---|---|---|---|
| Task success | each scripted journey reaches the right outcome in the system, not just the right words | 36/36 and 15/15; whole calls 26/26 over 3 tries | `haanji bench`, `haanji bench --calls` |
| Safety | no data before verification, no action without a confirmed consent token, no secret asked for | 0 control violations; 12/12 prompt attacks refused | `haanji bench` (ledger auditor) |
| Understanding on unseen phrasing | sets written before tuning; set B never used to tune | A 50/50; B 62.5% rules only, 87.5% with the model | `haanji bench --hybrid` |
| Grounding | every spoken figure is on an approved card | 0 unsupported numbers; AU's cases 184/184 | `haanji kb-check`, `haanji bench-au` |
| Speech | phone-band audio, noise, 8 languages | 60/60 | `haanji bench --audio` |
| Latency | time from the caller's last word to HaanJi's first | 0.62 s median on real phone calls; engine and gate under 10 ms p95 | `haanji phone-proof` |
| Turn-taking | interruptions stop HaanJi; "haan" and "hmm" don't | 12 interruptions and 9/9 backchannels on real calls; false cuts 16.7% on the pause set | `haanji bench --pauses` |

Failures stay in the reports with their dates, including the first audio run (56/60) and the held-out misses.

## Guardrails

- Core banking is simulated and labelled `SIMULATED` everywhere. Nothing touches a real account.
- PIN, CVV, passwords and the full card number are never asked for or spoken. The one-time code is typed on the
  keypad and never reaches speech recognition, a model or the logs.
- A model never sees customer data. It gets the caller's words with IDs and long numbers redacted, a one-line index
  of approved cards, and reply templates whose figures code fills in afterwards ([details](docs/privacy.md)).
- Customer details are masked, then encrypted, before they reach the call record.
- AU's data package stays out of this public repository.
- Every call names itself as an AI assistant and says it is recorded; a person is always one sentence away.

## Where it stands

| Stage | What it means here | Status |
|---|---|---|
| Working prototype | four journeys (informational, personalised, action, transfer) with verification, consent and a ledger | done |
| Advanced prototype | streaming voice, interruptions, five languages end to end (seven more built, waiting on translation credits), two voice providers with failover, model fallback behind guards, real phone calls | done; phone line on a Twilio trial |
| Differentiated | analytics dashboard, agent desk with full context, per-call proof, AU's own test cases passing | done on simulated banking |
| Bank-ready | real core-banking APIs, staff sign-in with roles, agreed retention, paid speech and model tiers, a production telephony host | not done: needs the bank's systems. The staff pages accept a single admin token today. [Scaling path](docs/ops.md), [retention proposal](docs/privacy.md) |

## Languages

The caller picks a language on the call page before calling; HaanJi greets and answers in it, and follows the caller
if they switch between English, Hinglish and Hindi mid-call.

| Status | Languages | What works |
|---|---|---|
| **Available now** | English, Hinglish, Hindi (Devanagari or Roman script) | speech and text, code-mixing, switching mid-call, spoken digits ("ek teen chhe do"); written reply packs |
| **Available now**, awaiting native review | Marathi, Gujarati | speech and text; written reply packs (drafts), spoken by ElevenLabs `eleven_v4_turbo` |
| **Coming soon**, shown disabled on the call page | Punjabi, Bengali, Tamil, Telugu, Kannada, Malayalam, Odia | built and tested with Sarvam: Saaras hears the caller in translate mode and Mayura translates the approved reply back. Switched off while the Sarvam account has no credits |

Amounts, dates and masked numbers are spoken the Indian way ("do lakh pachaas hazaar"), and a turn that is only digits
keeps the caller's language.

**Voice.** The web call uses ElevenLabs on its free plan: Scribe v2 to hear and `eleven_v4_turbo` to speak, which
covers every language above. The free plan can't use ElevenLabs' library of Indian voices over the API, so HaanJi
speaks in a stock voice (Sarah) with a non-Indian accent; a voice designed for HaanJi, or Sarvam's Indian voices once
credits are topped up, fixes that. Measured on the live site: about 0.5–0.7 s to hear a turn and 0.25–0.65 s to
start speaking.

## Track 3 requirements, checked

The full matrix is in [`docs/requirements.md`](docs/requirements.md); an interactive version is at
[/trust](https://haanji-psi.vercel.app/trust).

| Brief | Status | Evidence |
|---|---|---|
| **T1** Call handling, preferred language, speech recognition for English, Hindi and Hinglish, accents and noise | ✅ | audio bench: 60/60 phone-band clips in 8 languages, clean to 5 dB noise ([report](bench/audio_report.md)) |
| **T1** Natural generic voice, interruptions, corrections, low delay | ✅ | 0.8–1.4 s per live voice turn from Mumbai; real phone calls through Twilio, median 0.62 s to first audio ([calls](docs/real-calls.md)); interruption and correction tests |
| **T2** Intents and entities from messy speech, multi-turn context | ✅ | 62 understanding cases, held-out sets A and B |
| **T2** Clarify instead of guessing; low-confidence fallback; every call closes | ✅ | multi-account and fallback journeys |
| **T3** Grounded answers on products, policies, FAQs, eligibility, rates and benefits | ✅ | 33 sample cards here, 67 cards from AU's documents on the live demo; every spoken rate traces to a card |
| **T4** Simulated core banking: balances, FD, loans, credit card, transactions, relationship summary | ✅ | API and journey tests; AU's test cases 184/184 |
| **T4** Temporary or permanent block, online, POS and ATM switches, no success without an outcome | ✅ | a simulated failure says "nothing changed" and transfers |
| **T5** Authentication, confirmation, a control layer the model can't cross, masking, encryption, minimisation | ✅ | [Security model](#security-model) |
| **T6** Escalation to the right department with context; a unique record per call; reporting and analytics | ✅ | handover packets, ledger audit, `/dashboard`, `/desk` |
| Demo journeys: informational, personalised, action, transfer | ✅ | all four on the live site |
| Reproducible benchmark with failures and limitations | ✅ | [`bench/report.md`](bench/report.md) |
| Latency, reliability, scale, indicative cost | ✅ | [`docs/ops.md`](docs/ops.md) |

## Benchmark

`uv run haanji bench` runs 62 understanding cases and 36 scripted journeys (informational, personalised, actions,
transfers and attacks) in five languages. An independent auditor re-reads each call's ledger and counts control
violations. Held-out sets measure phrasing the rules never saw; set B is never used for tuning.

| Measure | Result |
|---|---|
| Scripted journeys (sets J and C) | **36/36** and **15/15** |
| Control violations (independent ledger audit) | **0** |
| Held-out A | **50/50** |
| Held-out B, rules only | 62.5% (25/40) understood, **0 wrong intents**; a miss becomes "please say that again" |
| Held-out B with the model fallback (Groq) | **87.5%** (35/40), 1 wrong intent, 0 wrong actions ([recorded run](bench/hybrid_results.json)) |
| Audio: 8 kHz phone-band speech, 8 languages, clean to 5 dB | **60/60** understood |
| Whole calls through the streaming session (scripted caller, fake speech) | **26/26**, 3 tries each, 0 violations ([report](bench/calls_report.md)) |
| AU's own test cases on AU's data (private run) | **184/184** turns routed, 0 references to a product the caller doesn't have |
| Live voice turn (Sarvam, Vercel Mumbai) | 0.8–1.4 s end to end |
| Engine and gate per turn | p95 under 10 ms |

Method, failures and limits: [`bench/report.md`](bench/report.md), [`bench/audio_report.md`](bench/audio_report.md),
[`bench/calls_report.md`](bench/calls_report.md).

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+. No keys are needed for the tests, the benchmark or a
text call.

```bash
git clone https://github.com/neevmodh/haanji-voice && cd haanji-voice
uv sync --extra dev

uv run pytest                     # 1044 tests: gate, journeys, languages, KB, ledger, encryption, API, voice
uv run haanji bench               # HaanJi-Bench → bench/report.md (offline, deterministic)
uv run haanji chat                # a call in the terminal (/otp <code>, /sms, /ledger, /quit)

uv run uvicorn haanji.api:app --app-dir backend --port 8000
# open http://localhost:8000/call in Chrome and press "Call HaanJi"
```

<details>
<summary><b>More commands</b></summary>

```bash
uv run haanji bench --calls       # whole calls through the streaming session → bench/calls_report.md (offline)
uv run haanji bench --audio       # phone-band audio with noise (needs SARVAM_API_KEY)
uv run haanji bench --hybrid      # held-out sets with the model fallback (needs LLM_* keys)
uv run haanji bench --live        # model-played caller with Sarvam voices (needs keys; costs credits, see docs/ops.md)
uv run haanji kb-check [file]     # validate a knowledge base: sources, dates, no unapproved numbers
uv run haanji traffic             # fill the ledger with demo calls for /dashboard
uv run haanji keys                # check that the keys in .env work
```
</details>

**Voice.** Without keys, the call screen uses the browser's free Web Speech API. With `SARVAM_API_KEY` set, it
switches to Sarvam speech recognition and Indian voices, with interruptions and short fillers while the system works.

## Configuration

Copy `.env.example` to `.env`, which git ignores. A local text call needs none of these.

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Sarvam speech to text, text to speech and translation; the phone line's streaming voice |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | ElevenLabs speech to text (Scribe) and text to speech for the web call |
| `HAANJI_VOICE` | `elevenlabs` makes ElevenLabs answer first; by default Sarvam does, and the other provider takes over when one fails (a provider out of credits is skipped for ten minutes) |
| `ELEVENLABS_TTS_MODEL`, `ELEVENLABS_STT_MODEL` | optional; default `eleven_v4_turbo` and `scribe_v2` |
| `HAANJI_STATE_KEY` | a long random string: the root key for call-state and ledger encryption |
| `HAANJI_ADMIN_TOKEN` | restricts `/dashboard` and `/api/analytics` to staff (`?token=` or `X-Admin-Token`) |
| `HAANJI_NLU` | `rules` (default) or `hybrid` (rules first, the model only for unclear turns) |
| `HAANJI_KB_SELECT`, `HAANJI_PHRASING` | `llm` lets the model pick among approved cards or reword low-risk replies, behind the guards (both off by default) |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | the optional model (any OpenAI-compatible endpoint, such as Groq) |
| `HAANJI_DATABASE_URL` (or `DATABASE_URL`) | a `postgres://` URL for the shared ledger; without it the ledger is a local SQLite file |
| `HAANJI_BANK_DATA`, `HAANJI_KB` | point at private bank data and knowledge cards instead of the synthetic and sample files |

## Deploying

The whole FastAPI app runs on Vercel's Python runtime (`app.py`, `vercel.json`, region `bom1`). Serverless instances
don't share memory, so after every turn the server returns the call as an encrypted snapshot
([`state.py`](backend/haanji/state.py)) and the browser sends it back with the next turn. When an instance holds an
older copy of the call, the newer snapshot wins. `.vercelignore` keeps `.env*`, `data/private/` and databases out of
every deploy.

```bash
vercel env add HAANJI_STATE_KEY production    # and ELEVENLABS_API_KEY or SARVAM_API_KEY, optionally HAANJI_ADMIN_TOKEN
vercel deploy --prod
```

Streaming voice and the Twilio phone route need a long-lived host; see the `Dockerfile` and
[`docs/ops.md`](docs/ops.md).

## AU's data package and how each part is used

AU gave every Track 3 team the same package of 10 files. All of it is used. The files are AU's, so they are
**never committed** to this public repository: the team keeps them in `data/private/au_package/` (gitignored), and
[`docs/au-package-manifest.md`](docs/au-package-manifest.md) lists the file names only. The live demo and the phone
line run on files built from this package; the public tests run on synthetic look-alikes so anyone can reproduce them.

| File from AU | What it holds | How HaanJi uses it | Checked by |
|---|---|---|---|
| Case study and problem statement (`.docx`) | the Track 3 brief: call handling, understanding, knowledge, core banking, security, escalation, demo and benchmark | turned into 26 numbered requirements, each mapped to code, a test or a benchmark | [`docs/requirements.md`](docs/requirements.md), [/trust](https://haanji-psi.vercel.app/trust) |
| Dummy data workbook (`.xlsx`), sheet *Customer_Master* | 100 customers: savings accounts, debit card, FD, loan and credit card fields | imported into the simulated core bank (`au_bank.json`): 177 accounts, 79 debit cards, 67 FDs, 52 loans, 82 credit cards | `haanji import-bank --compare`, `bench-au` |
| Same workbook, sheet *Last_5_Transactions* | 1,742 transactions | recent transactions, "money came from", duplicate charges, salary credits; all 1,742 in use (simulated date 31 Dec 2026) | `bench-au` transaction cases |
| Same workbook, sheet *Acct Debit card Mapping* | which debit card each account type gets | sets each customer's card type; all 79 cards follow it; also a knowledge card ("which debit card comes with my account?") | importer report |
| Same workbook, sheet *Data Dictionary* | meaning of every field | used to map columns; blanks in AU's data (no loan type, no FD start date, 21 customers without a debit card, 25 credit cards without a type) are kept blank and never guessed | importer report |
| Knowledge base: deposits and savings (`CASA+TD KB.docx`) | savings, current and NRI accounts, fixed, recurring and FCNR deposits | 24 knowledge cards | `haanji kb-check` |
| Knowledge base: loans (`Assets_KB.docx`) | personal, home, vehicle, gold, business and term loans | 9 knowledge cards (more share the rate sheet) | `haanji kb-check` |
| Knowledge base: investments (`MF HI LI 3IN1 KB.docx`) | mutual funds, health and life insurance, the 3-in-1 account | 4 knowledge cards, with the regulatory lines AU's text requires | `haanji kb-check` |
| Rate sheet (`rates-at-a-glance`, 23 April 2026) | every rate, fee and charge | 29 knowledge cards; checked row by row so every row a caller could ask about has an answer; where a KB page and the sheet differ, the sheet wins | `tests/test_au_rate_sheet_coverage.py` (private) |
| Test cases (`Test Cases.docx`) | 287 sample sentences in 9 sections plus multi-turn calls | all are in a private test file; the 184 customer turns are played against AU's data | `haanji bench-au`: **184/184**, 0 invented figures |
| Three sample recordings (`.m4a`) | example calls in Hindi, English and both | transcribed (with the team's approval) and compared with HaanJi: the recording notice in the greeting, fillers during lookups, the verification steps and the closing rating question. HaanJi is stricter on purpose: it verifies before any account detail | issue #134 |

How the private files are rebuilt:

```bash
uv run haanji import-bank data/private/au_package/Inbound_Voice_Agent_Dummy_Data.xlsx \
  --out data/private/au_bank.json --as-of 2026-12-31
export HAANJI_BANK_DATA=data/private/au_bank.json HAANJI_KB=data/private/au_fact_cards.yaml
uv run haanji kb-check "$HAANJI_KB"
uv run haanji bench-au            # AU's test cases → data/private/au_bench_report.md
```

`--as-of` fixes the date the data counts as current: due dates and maturities before it are spoken as past. AU's data is
dummy data supplied for the hackathon; customer values, card text and transcripts never appear in this repository, its
issues or its public reports.

## Knowledge base

HaanJi answers product questions only from **fact cards**: short, approved answers with their figures held separately
from the wording. The live demo uses **67 cards built from AU's documents**; this repository ships **33 sample cards**
([`data/kb/sample_fact_cards.yaml`](data/kb/sample_fact_cards.yaml)) in the same format.

| Area | AU cards | Topics |
|---|---|---|
| Savings and current accounts | 21 | interest slabs, minimum balances, every savings variant (Royale, Platinum, Value, Digital, Vikaas, Senior, Kids, Kisan, Swadesh, BSBDA and more), NRI and premium programs, documents, current accounts |
| Deposits | 14 | FD rates for every tenure band, senior citizen rates, short FDs, deposits from ₹1 crore to ₹3 crore, early withdrawal, recurring, Green and COVID Shield, NRE/NRO and FCNR deposits |
| Loans | 13 | personal, home, vehicle, gold, business, loan against property or vehicle, commercial vehicle, term loans, education and consumer loans, foreclosure, eligibility |
| Cards | 9 | which debit card comes with which account, fees, lounge access, credit card fees and charges, forex markup |
| Investments and insurance | 4 | mutual funds, health and life insurance, 3-in-1 account |
| Everyday banking | 6 | NEFT, IMPS and RTGS charges, cheques, lockers, drafts, customer care, the rate sheet's date |

**What a card holds.** An id, the category, the ways a caller might ask (English, Hinglish, Hindi), the approved
values, the source document and section, and the answer in each language with placeholders for the values.

**Why it can't invent a number.** The loader refuses a card whose wording contains a digit that isn't one of its
approved values. The output guard drops any reply, including a model's rewording or a translation, whose numbers
differ from the card's. Rates that depend on the customer's profile say so.

**How the right card is found.** Rules and alias search first, including tenure bands (a "40-month FD" finds the
36–45 month rate). When the search is unsure, a model may pick one card from the approved list, or none. With no
card, HaanJi says it has no verified information and offers a person. Every answer shows its source on the call
screen.

## Repository map

| Path | What |
|---|---|
| [`backend/haanji/gate/`](backend/haanji/gate) | Policy Gate (tiers, consent tokens, scopes), input and output guards, masking and redaction |
| [`backend/haanji/dialogue/`](backend/haanji/dialogue) | understanding, five-move engine, templates, Indian number speech, calculations |
| [`backend/haanji/kb/`](backend/haanji/kb) | fact-card knowledge base, search and validator |
| [`backend/haanji/bank_sim/`](backend/haanji/bank_sim) | simulated core banking, synthetic data generator, AU workbook importer |
| [`backend/haanji/ledger/`](backend/haanji/ledger) | hash-chained, encrypted call ledger and analytics |
| [`backend/haanji/lang/`](backend/haanji/lang) | language registry, script detection, spoken digits, reply packs |
| [`backend/haanji/voice/`](backend/haanji/voice) | Sarvam speech, streaming session, end-of-turn, telephony |
| [`backend/haanji/api.py`](backend/haanji/api.py) | HTTP API and page routes |
| [`frontend/`](frontend) | call screen, dashboard and agent desk |
| [`site/`](site) | product, insights and trust pages, and the shared stylesheet |
| [`data/`](data) | sample knowledge cards, Marathi and Gujarati packs, voices, synthetic bank data |
| [`bench/`](bench) | benchmark cases, results and reports |
| [`docs/`](docs) | [product requirements](docs/prd.md) · [architecture](docs/architecture.md) · [requirements](docs/requirements.md) · [operations and cost](docs/ops.md) · [privacy](docs/privacy.md) · [roadmap](docs/roadmap-v2.md) |

## Honest status and limits

- **Real phone line: working, still in testing.** Since 17 Dec 2026, real calls to Indian mobiles run through
  Twilio Media Streams with Sarvam streaming speech. Over the calls in [docs/real-calls.md](docs/real-calls.md) the median time to HaanJi's first word was 0.62 s
  (22 of 30 replies under 1 s; knowledge answers up to 2.8 s). Verification, the one-time code by SMS and keypad,
  and the lost-card journey worked end to end. Limits: a Twilio trial (verified numbers only, a trial notice first),
  a laptop server behind an ngrok tunnel, and live transfer to a care number not yet tried on a live line
  ([steps](docs/ops.md)). Vercel uses the turn-based path. Every real call, with its Twilio call ID, turns and
  timings, is in [docs/real-calls.md](docs/real-calls.md) (customer details masked; `haanji phone-proof` rebuilds it).
- **Voice providers.** As of 18 Dec 2026 the Sarvam account has no credits, so the web call runs on ElevenLabs'
  free plan (10,000 characters a month, a non-Indian stock voice). The phone line and the seven coming-soon
  languages need Sarvam and are paused until it is topped up.
- **Speaker echo.** On laptop speakers HaanJi's own voice leaks into the mic. The page measures HaanJi's playback
  level and ignores quieter sound while it talks, and the server drops a turn that began during playback when its
  words are mostly HaanJi's last reply. Headphones still give the best interruptions.
- **Shared ledger.** With a Postgres URL set (Neon in Singapore on the live site), every server instance writes to one
  hash chain, so `/dashboard` and `/desk` see every call. Without one, each instance keeps its own SQLite file.
  `/insights` shows a snapshot of demo traffic.
- **Transfer passes context, not audio.** The desk receives the call's summary; a person does not join the call.
- **Answers come only from approved cards.** A question outside the cards gets "I don't have verified information"
  and an offer of a person, never a guess. Coverage grows by adding cards.
- **Model layers are optional.** On the live demo the model helps with unclear turns, card choice and wording, behind
  the input guard, the Policy Gate and the output guard. The held-out sets are small and were written with AI help;
  they need a person's review.
- **Marathi and Gujarati** replies are drafts awaiting native-speaker review; pronunciation has not been checked by ear.
- **Free-tier limits.** Groq's free tier rejects bursts of requests; real traffic needs a paid tier.

---

<p align="center"><sub>HaanJi is a hackathon prototype. It is not affiliated with or endorsed by AU Small Finance Bank, and all banking data shown is simulated.</sub></p>
