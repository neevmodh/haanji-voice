# Architecture

> **The AI talks. The Policy Gate decides.**

```
 Caller (browser call today; SIP/phone line later)
   │ audio (echo cancellation, noise suppression)            ▲ audio
   ▼                                                         │
 ┌──────────────────────── Voice layer ─────────────────────────────┐
 │ turn detection + barge-in → speech-to-text (Sarvam Saaras)       │
 │                              text-to-speech (Sarvam Bulbul) ◄────┤
 │ fallback: browser Web Speech API                                 │
 └──────────────┬───────────────────────────────────────▲───────────┘
                ▼ transcript (redacted before storage)   │ reply text + spoken text
 ┌──────────────────────── Call engine ─────────────────────────────┐
 │ understanding (English / Hindi / Hinglish) → one of five moves:  │
 │ ANSWER · CLARIFY · CONFIRM · ACT · TRANSFER                      │
 │ templates fill numbers from system data only; Indian number speech│
 └───────┬───────────────────────────┬──────────────────────────────┘
         │ product questions         │ proposals: tool name + small args
         ▼                           ▼
 ┌─ Knowledge base ─┐   ┌═══════════ POLICY GATE (plain code) ═══════════┐
 │ typed fact cards │   │ caller bound by caller ID, never by the model   │
 │ source + date    │   │ tier 1: knowledge factor · tier 2: keypad OTP   │
 │ no match = "I    │   │ strict argument allow-lists                     │
 │ don't know"      │   │ minimal, masked views per tool                  │
 └──────────────────┘   │ actions: single-use token bound to exact params │
                        │   + a clear yes in the caller's own words       │
                        │ lockouts, expiries, every decision audited      │
                        └═══════════════════════╤═════════════════════════┘
                                                ▼
                        ┌─ SIMULATED core banking ─┐
                        │ synthetic UC3-shaped data │
                        │ results carry ref IDs     │
                        └────────────┬──────────────┘
                                     ▼
 Call Ledger (SQLite, SHA-256 hash chain, redacted) → bench auditor, agent desk, analytics
 Keypad digits (DTMF) ──────────────► Policy Gate only (never speech-to-text, model or logs)
```

## Why a separate Policy Gate

A voice agent that can block cards is only as safe as its weakest instruction-following moment. HaanJi doesn't rely on the language layer behaving. The understanding layer, whether rules today or a language model later, can only propose one of eleven named tools with a few allowed arguments. Everything that matters for safety is ordinary code with unit tests:

| Risk | Control in the gate |
|---|---|
| Revealing someone else's data | the customer is bound from caller ID + verification; tools take no customer identifier; unknown arguments are refused |
| Acting without the customer's intent | single-use confirmation token bound to the exact action and card; consent read from the caller's own words by a deterministic yes/no classifier; expiry after 2 minutes |
| Claiming an action happened when it didn't | outcome sentences are filled only from the system result and its reference ID; failures route to a human |
| Leaking secrets | OTPs travel only through the keypad channel; spoken OTP/PIN/CVV is refused and redacted; only last 4 digits leave the gate |
| Brute force | 3 failed verifications or codes lock the session and transfer to a human; the count lasts 15 minutes across new calls |
| A scammer guiding the caller | remote-control apps, secrecy or dictation pause every action except blocking a card |
| Prompt injection / social engineering | injection and impersonation patterns are refused and logged as security events; even if missed, the gate has nothing to give |

`tests/test_architecture.py` enforces that the dialogue, knowledge and voice modules never import the bank simulator, and that the gate has no language-model dependency.

## Authentication tiers

| Tier | How | Unlocks |
|---|---|---|
| 0 · General | none | product information, rates, documents, recommendations |
| 1 · Verified | caller ID is a registered mobile **and** the caller states the last 4 digits of their debit card or a savings account | balances, FD, loan/EMI, credit card, debit card status, transactions, relationship summary |
| 2 · Strong | tier 1 **and** a one-time code sent by (simulated) SMS, typed on the keypad | card block/unblock, online/POS/ATM controls |

In production the knowledge factor and code would be replaced by the bank's approved IVR authentication (for example TPIN or OTP); the gate's interface stays the same.

## Five moves

| Move | Trigger | Example |
|---|---|---|
| Answer | grounded KB fact or verified data | "Senior citizens ko 1 saal ke FD par 7.75 percent…" |
| Clarify | missing or ambiguous detail, unclear input | "Aapke do savings account hain… Kaunsa?" |
| Confirm | before any action | "Confirm kar loon: … permanent block. Kar doon?" |
| Act | gate executed and the system returned a reference | "Ho gaya… Reference number BLK-88213." |
| Transfer | asked for a human, fraud, failure, lockout, repeated misunderstanding, frustration | handoff packet to Cards / Fraud / Loans / Deposits / Customer care |

Verification prompts are shown as a sixth label, *Verify*, in the demo panel.

## Making it feel like a real conversation

- no menus: the caller just talks, in any of the three languages, and HaanJi mirrors their language turn by turn
- one-breath answers, Indian number speech ("do lakh pachaas hazaar"), dates and card endings spoken naturally
- barge-in: talking over HaanJi stops playback at once
- memory within the call: "aur usse kitna milega?" resolves to the FD just discussed
- mid-sentence corrections: "nahi nahi, credit card wala" re-proposes the action for the other card
- frustration detection offers a person before the caller has to ask
- warm transfer: the human agent gets a one-line summary and never asks the caller to repeat themselves

## Ledger and audit

Every turn, gate decision, keypad event (length only), handoff, latency sample and call outcome is appended to a SQLite table in which each row stores the SHA-256 of the previous row. `CallLedger.verify()` recomputes the chain and reports the first altered or missing row. Free text is redacted before storage. The benchmark's control auditor reads this ledger independently of the gate.

## Round 2: the streaming call path and the guarded model layers

Added in December 2026. Every row says where the evidence is; "not measured" means no test or run backs it yet.

### The turn, from the caller's voice to HaanJi's

```
 caller audio → speech socket (Sarvam, kept open by SttSupervisor, language reconfigured live)
   → turn manager (voice/turns.py): backchannel, echo and barge-in classification; hold for an unfinished sentence
   → INPUT GUARD (gate/input_guard.py): instruction override, role-play, prompt extraction, other-customer, full-number asks
        a hit becomes a refusal intent and the model is never called
   → ID masking (gate/masking.py): PAN, Aadhaar (checksum), voter ID, passport, UPI and email are replaced before any model or log
   → UNDERSTANDING: rules first; a model (HAANJI_NLU=hybrid) only when the rules have no answer, a marker word, or a follow-up;
        it may only choose among the intents the current state allows, and the engine re-checks that
   → POLICY GATE (plain code): identity tier, scope, consent token, every action. The model proposes nothing the gate has not allowed.
   → KNOWLEDGE: lexical search, or a model that picks one approved card or "none" (HAANJI_KB_SELECT=llm)
   → TEMPLATE: every amount, date, rate, card ending and reference ID is filled from system data or an approved card
   → PHRASING (HAANJI_PHRASING=llm): the model rewrites the wording of low-risk replies around placeholders; code fills the facts
   → OUTPUT GUARD (gate/output_guard.py): a rewritten sentence that adds or changes a number, promises an action that did not happen,
        or runs too long is thrown away and the template is spoken
   → speech out (Sarvam voice), sentence by sentence, with playback marks so a barge-in knows what was actually heard
```

Only ANSWER, CLARIFY, GREET and CLOSE replies can be reworded; VERIFY, CONFIRM, ACT and TRANSFER replies (identity, one-time code, consent, the action, the handoff) never are. Consent is a deterministic yes or no, never the model's reading.

### Rail types, in NeMo Guardrails terms

| Rail | HaanJi | Evidence |
|---|---|---|
| input | input guard, ID masking | `tests/test_input_guard.py`, `tests/test_id_redaction.py`; set D attacks 12/12 refused with no model call |
| dialogue | five moves, templates, consent | journeys 36/36 and set C 15/15 in `bench/report.md` |
| retrieval | approved fact cards, optional model card selection | 69 new questions, whole engine: search alone 36, with the model 63, wrong cards 16 and 1 (`bench/ai_first_cases.yaml`); labels written by an AI |
| execution | the Policy Gate | 0 control violations in every bench run |
| output | output guard | `tests/test_output_guard.py`; phrasing live run 5 of 8 eligible turns accepted (`bench/phrasing_ab.md`) |

The pattern follows Rasa CALM (the model reads the caller, code runs the flow), Pipecat and LiveKit (turn detection and interruption handling) and NeMo-style rails. Nothing in HaanJi was copied from them.

### Voice path properties

| Property | State | Evidence |
|---|---|---|
| A backchannel ("haan", "hmm") does not stop HaanJi; "nahi", "ruko" do | built | `tests/test_turns.py`, `bench --calls` |
| HaanJi's own echo is not heard as the caller | built | `tests/test_turns.py` |
| A false interruption is resumed | built | `tests/test_turns.py` |
| An unfinished sentence waits 0.6 s (0.8 s for digits) for its second half | built, heuristic only | `tests/test_end_of_turn.py`; Smart Turn is wired but not fed audio and not measured |
| Speech socket reopens after a close; falls back to a person when it cannot | built | `tests/test_stt_supervisor.py` |
| Stream socket needs the call's state (4401), is limited per IP (4429), turns run under a per-call lock shared with the REST routes | built | `tests/test_hardening.py` |
| Idle calls are closed and dropped | built | `tests/test_hardening.py` |
| First audio, from the caller's last sound | 1.5 s median, 3.6 s p90 on the live site (125 replies since 28 Dec, second AI check on); 0.90 s and 1.70 s before the check (25 Dec) | the live ledger, `haanji speedtest` |
| Real Twilio calls | 17 Dec, and 25 to 29 Dec on the current server, with a real transfer to a person | [real-calls.md](real-calls.md) |
| Marathi and Gujarati by a native speaker | **not verified** | |

### Model layers are off by default
`HAANJI_NLU`, `HAANJI_PHRASING` and `HAANJI_KB_SELECT` all default to the deterministic path. A provider that is slow, wrong or down only means the rules or the template answer. Every model call leaves one `llm_turn` ledger event; the dashboard's "AI usage and guardrails" panel reads them.
