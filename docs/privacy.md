# Privacy, data handling and retention

HaanJi is a prototype on synthetic data. This page says what a production deployment would store, for how long, and how, so the design can be reviewed before any real customer data is involved. Retention periods are **proposals** for AU's compliance team to set. They are not legal advice.

## What is collected per call

| Data | Where it goes | Form |
|---|---|---|
| Voice of the call, both sides | speech provider for transcription; the server's own disk when `HAANJI_RECORDINGS` names a folder (on for the AWS demo, off elsewhere) | one file per sentence, AES-256-GCM, its own key. A turn in which the record masks something (a code, a PIN, a card or ID number) is not saved, and keypad digits make no sound. The greeting tells every caller that the call is recorded |
| Caller words (transcript) | call engine → ledger | redacted before storage: secrets near digits → `[REDACTED]`, 8+ digit numbers → `[NUMBER-1234]`, spoken digits included |
| Keypad digits (OTP, verification) | Policy Gate only | never transcribed or logged; the ledger records only how many digits were typed |
| OTP | Policy Gate memory | kept as an HMAC with a 5-minute expiry; never stored in clear |
| Customer data shown to the caller | rendered from minimal per-tool views | last 4 digits only; full account or card numbers never leave the gate |
| Text sent to an optional language model | only on the turns that need it, and only when the model switches are on | see "What the model sees" below |
| Details the caller asked to have by SMS | the call page's simulated inbox, the encrypted call state, and the ledger | the same fields that were spoken: last 4 digits only, no links, no codes. On a phone call it is a real SMS, so the phone provider (Twilio, outside India) and the mobile operator also hold the text. This is for synthetic demo data only; a bank would send it through its own registered SMS service. `HAANJI_PHONE_DETAILS_SMS=0` turns it off |
| Gate decisions, actions, reference IDs, handoff packets, latency | ledger | hash-chained, tamper-evident |
| One line for each call: time, length, language, topics, specialists, reference IDs, how it ended | `calls` table beside the ledger | an index only: no name, number, sentence or balance |
| A random key made by the caller's browser | the browser; the `calls` table holds only a one-way code of it (HMAC-SHA-256) | lets that browser list and open its own calls |

## Proposed retention

| Record | Proposed period | Why |
|---|---|---|
| Call ledger (redacted turns, decisions, actions) | as per the bank's record-keeping policy for customer instructions | evidence of what was authorised and done |
| Call audio, if recording is switched on | 30 days in the demo (`HAANJI_RECORDING_DAYS`), then deleted; at once when the caller chooses "Forget my calls" | quality review; the redacted transcript already serves as the audit trail |
| Language-model inputs | not retained by HaanJi; provider retention switched off where the contract allows | redacted anyway |
| Analytics (intents, outcomes, latency) | aggregated, no free text | friction and capacity reporting |

Bank of America's Erica keeps voice interactions for a fixed period and masks personal data in stored transcripts ([Erica FAQ](https://info.bankofamerica.com/en/digital-banking/erica)). HaanJi follows the same pattern: masking at write time, plus a fixed and documented retention period.

## Who can open a past call

`/calls` lists the calls made in the same browser. The browser sends its random key; the server compares its one-way code. Anybody else gets "no such call", even with the call's ID. Staff see every call after signing in. A phone call has no browser, so only staff can open it.

"Forget my calls" removes the link between the browser and its calls for good. The redacted audit record stays, because a bank may not delete it, but it can no longer be tied to that browser. Clearing the browser's storage has the same effect for the caller.

The page can check a record itself: it receives the rows as stored, still encrypted, and works out each SHA-256 seal in the browser. A server without an encryption key refuses to hand out its rows.

## Deleting without breaking the audit chain

The ledger is a hash chain, so deleting a row in the middle would break verification. Planned approach for production: chain per day (or per shard). A day's chain is verified, sealed with its final hash, and then archived or deleted as a whole when its retention period ends. The sealed hashes stay, so older history can still be proven intact without keeping the content.

## Principles

- **Minimise.** Each tool returns only the fields its answer needs.
- **Mask at the source.** Redaction runs before anything is stored or sent to a model.
- **Secrets never travel by voice.** OTPs go through the keypad channel, and a spoken secret is refused and redacted.
- **Say what the caller is talking to.** HaanJi introduces itself as an AI assistant and offers a person at any time.
- **Generic voice.** The speech voice doesn't imitate any real person.


## What the model sees (when `HAANJI_NLU=hybrid`, `HAANJI_KB_SELECT=llm` or `HAANJI_PHRASING=llm`)

| Task | Sent to the model | Never sent |
|---|---|---|
| Understanding | the caller's sentence after redaction (PAN, Aadhaar, voter ID, passport, UPI, email, long numbers), wrapped in `<caller>` tags; a small context (the pending step, the previous intent) with every digit masked | balances, account or card numbers, names, any customer data |
| Card selection | the redacted question and the public card index (id, category, a line of the card's text) | any customer data |
| Phrasing | the reply template with placeholders such as `{amount}`, the last two caller sentences with digits replaced by `#`, the reply language | the facts that fill the placeholders: code fills them after the model has answered |
| Answer check (`HAANJI_CHECK=openai`, off by default) | the caller's sentence after redaction, the last turns, and the reply as a pattern such as `Your {acc_type} account ending {digits} has a balance of {amount}`; a product answer goes as it is, because it is public text | balances, dates, names, card or account endings from the bank record. Digits the caller says themselves are hidden only when they form an ID, a code or a long number |

With `HAANJI_SPARE=openai`, the caller's **voice** goes to OpenAI for speech-to-text while Sarvam cannot listen, and small talk goes to it as redacted text. With `LLM2_*` set to OpenAI, understanding and card selection do too, with the same hiding as above.

The answer check uses OpenAI, whose servers may be outside India. Requests ask not to be stored (`store: false`), which does not change the provider's own abuse-monitoring retention. The demo holds only made-up customers; a real bank would need to approve this or use a model hosted in India (`CHECK_BASE_URL` takes any OpenAI-compatible service).

Caller sentences that contain a government ID are not answered from it: HaanJi says it does not need it, and logs an `id_shared` security event without the value.

The ledger keeps one `llm_turn` event per model call: the task, the model name, the time, the outcome or the guard's reason, the token count when the provider reports one, and for phrasing the rewritten template with secrets and long numbers removed. It does not keep the caller's raw sentence in that event.

Provider retention: in this prototype synthetic or benchmark text has gone to Groq (until 26 December), OpenAI (understanding, card selection, answer check), ElevenLabs (the voice) and Sarvam (speech and phrasing); on 16 December 2026, with the team's approval, AU's three sample recordings also went to Sarvam for speech-to-text. AU's customer data is dummy data supplied for the hackathon. Before real customer data or audio goes to either, the provider's retention terms must be checked and agreed; this document does not claim what they are.
