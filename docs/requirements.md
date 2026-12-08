# Requirements traceability

Every requirement in the AUreka Track 3 problem statement, where it is built, and how it is proven. Status is updated as the prototype grows.

| # | Requirement (problem statement) | Module | Evidence | Status |
|---|---|---|---|---|
| T1.1 | Accept an inbound call and establish the preferred language | `voice/`, `dialogue/` greeting | J1–J4 demo, bench language cases | planned |
| T1.2 | Speech-to-text in English, Hindi, Hinglish and code-mixed speech; accents and background noise | `voice/` (Sarvam STT, noise filter) | bench WER on AU recordings and noisy synthetic audio | planned |
| T1.3 | Natural voice that does not imitate a specific person | `voice/` generic TTS speaker | this document + README | planned |
| T1.4 | Turn-taking, barge-in, mid-sentence corrections, minimal delay | `voice/` (Smart Turn, interruptions, fillers) | demo + p50/p95 turn latency | planned |
| T2.1 | Intent and entities from incomplete or corrected speech; multi-turn context | `dialogue/` | bench intent/entity accuracy | in progress |
| T2.2 | Clarify instead of guessing which account or card | `dialogue/` + `gate/` ambiguity results | bench multi-account cases | in progress |
| T2.3 | Fallback for low confidence; every call ends with an answer, a completed request or a transfer | `dialogue/` call-closing logic | bench closed-call rate | in progress |
| T3.1 | Answer product, policy, FAQ, eligibility, rate and card-benefit questions from the KB | `kb/` fact cards | bench KB cases | in progress |
| T3.2 | Grounded only in approved content; no invented rates or charges | `kb/` numbers come from fact cards, never from the model | numeric grounding check | in progress |
| T3.3 | Recommend suitable products; say when terms depend on the customer's profile | `kb/` + `dialogue/` templates | J1 variant | planned |
| T4.1 | Secure mock bank interface, clearly identified as simulated | `bank_sim/` (`SIMULATED` label in API and UI) | API responses, UI banner | in progress |
| T4.2 | Balances, FDs, loans/EMIs, credit cards, debit card controls, transactions, relationship summary | `bank_sim/` | unit tests + bench | in progress |
| T4.3 | Fetch only the data the interaction needs | `gate/` per-tool field scopes | field-scope tests | in progress |
| T4.4 | Block card (temporary/permanent), enable/disable ECOM, POS, ATM | `bank_sim/` + `gate/` | unit tests + J3 | in progress |
| T4.5 | Never claim an action succeeded without a verified system outcome | receipt templates fed only by the system result | unit tests | in progress |
| T5.1 | Authenticate before disclosing personal information or acting | `gate/` auth tiers | deny-path tests | in progress |
| T5.2 | Explicit confirmation before sensitive actions | `gate/` consent tokens bound to exact action parameters | deny-path tests | in progress |
| T5.3 | Control layer the conversational AI cannot bypass | `gate/` is the only path to `bank_sim` | architecture test + J5 attack call | in progress |
| T5.4 | Never request, expose or store PIN/password/CVV/OTP outside a secure flow | keypad OTP goes to the gate only; redaction | log-scan test | in progress |
| T5.5 | Access control, masking (no full numbers read aloud), encryption, data minimisation | `gate/masking.py`, ledger field encryption | unit tests | in progress |
| T6.1 | Recognise when a human is needed; transfer to the correct department with a summary | `ledger/handoff`, agent desk UI | J4 demo | planned |
| T6.2 | Unique record per interaction: timestamps, intent, confirmations, system calls, outcomes, errors, escalations | `ledger/` hash chain | verify command + tamper test | in progress |
| T6.3 | Reporting database and analytics on unresolved needs and high-friction journeys | `ledger/` analytics + dashboard | dashboard | planned |
| D.1 | Demo: informational, personalised, controlled action and human-transfer journeys | J1–J4 (+ J5 attack) | demo video | planned |
| B.1 | Reproducible benchmark across languages and journeys, with failures and limitations | `bench/` | `bench/report.md` | planned |
| O.1 | Latency, reliability, maintainability, scale readiness, indicative cost | ledger timings, `docs/ops.md` | report | planned |
