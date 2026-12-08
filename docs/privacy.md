# Privacy, data handling and retention

HaanJi is a prototype on synthetic data. This page says what a production deployment would store, for how long, and how, so the design can be reviewed before any real customer data is involved. Retention periods are **proposals** for AU's compliance team to set. They are not legal advice.

## What is collected per call

| Data | Where it goes | Form |
|---|---|---|
| Caller audio | speech provider for transcription only | not stored by HaanJi (prototype); see retention below |
| Caller words (transcript) | call engine → ledger | redacted before storage: secrets near digits → `[REDACTED]`, 8+ digit numbers → `[NUMBER-1234]`, spoken digits included |
| Keypad digits (OTP, verification) | Policy Gate only | never transcribed or logged; the ledger records only how many digits were typed |
| OTP | Policy Gate memory | kept as an HMAC with a 5-minute expiry; never stored in clear |
| Customer data shown to the caller | rendered from minimal per-tool views | last 4 digits only; full account or card numbers never leave the gate |
| Text sent to an optional language model | only on turns the rules couldn't place | the caller's sentence after redaction; never customer data |
| Gate decisions, actions, reference IDs, handoff packets, latency | ledger | hash-chained, tamper-evident |

## Proposed retention

| Record | Proposed period | Why |
|---|---|---|
| Call ledger (redacted turns, decisions, actions) | as per the bank's record-keeping policy for customer instructions | evidence of what was authorised and done |
| Call audio, if recording is switched on | short, fixed period for quality review, then deleted | the redacted transcript already serves as the audit trail |
| Language-model inputs | not retained by HaanJi; provider retention switched off where the contract allows | redacted anyway |
| Analytics (intents, outcomes, latency) | aggregated, no free text | friction and capacity reporting |

Bank of America's Erica keeps voice interactions for a fixed period and masks personal data in stored transcripts ([Erica FAQ](https://info.bankofamerica.com/en/digital-banking/erica)). HaanJi follows the same pattern: masking at write time, plus a fixed and documented retention period.

## Deleting without breaking the audit chain

The ledger is a hash chain, so deleting a row in the middle would break verification. Planned approach for production: chain per day (or per shard). A day's chain is verified, sealed with its final hash, and then archived or deleted as a whole when its retention period ends. The sealed hashes stay, so older history can still be proven intact without keeping the content.

## Principles

- **Minimise.** Each tool returns only the fields its answer needs.
- **Mask at the source.** Redaction runs before anything is stored or sent to a model.
- **Secrets never travel by voice.** OTPs go through the keypad channel, and a spoken secret is refused and redacted.
- **Say what the caller is talking to.** HaanJi introduces itself as an AI assistant and offers a person at any time.
- **Generic voice.** The speech voice doesn't imitate any real person.
