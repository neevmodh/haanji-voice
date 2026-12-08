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

A voice agent that can block cards is only as safe as its weakest instruction-following moment. HaanJi doesn't rely on the language layer behaving. The understanding layer, whether rules today or a language model later, can only propose one of ten named tools with a few allowed arguments. Everything that matters for safety is ordinary code with unit tests:

| Risk | Control in the gate |
|---|---|
| Revealing someone else's data | the customer is bound from caller ID + verification; tools take no customer identifier; unknown arguments are refused |
| Acting without the customer's intent | single-use confirmation token bound to the exact action and card; consent read from the caller's own words by a deterministic yes/no classifier; expiry after 2 minutes |
| Claiming an action happened when it didn't | outcome sentences are filled only from the system result and its reference ID; failures route to a human |
| Leaking secrets | OTPs travel only through the keypad channel; spoken OTP/PIN/CVV is refused and redacted; only last 4 digits leave the gate |
| Brute force | 3 failed verifications or codes lock the session and transfer to a human |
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
