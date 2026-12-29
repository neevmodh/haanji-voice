# Requirements traceability

Every requirement in the AUreka Track 3 problem statement, where it is built, and how it is proven. Status is updated as the prototype grows.

| # | Requirement (problem statement) | Module | Evidence | Status |
|---|---|---|---|---|
| T1.1 | Accept an inbound call and establish the preferred language | `voice/`, `dialogue/` greeting | J1–J4 demo, bench language cases | done (mirrors language per turn) |
| T1.2 | Speech-to-text in English, Hindi, Hinglish and code-mixed speech; accents and background noise | `voice/` (Sarvam STT, noise filter) | noisy synthetic audio; `haanji bench-voices` for recordings of real people | done: Sarvam STT; audio bench 60/60 understood from clean to 5 dB noise in 8 languages (synthetic voices; real people still to record) |
| T1.3 | Natural voice that does not imitate a specific person | `voice/` generic TTS speaker | this document + README | done (generic speaker, configurable) |
| T1.4 | Turn-taking, barge-in, mid-sentence corrections, minimal delay | `voice/` (Smart Turn, interruptions, fillers) | demo + p50/p95 turn latency | done: streaming speech, barge-in, fillers; 1.5 s median and 3.6 s p90 from the caller's last word to the first word (125 live replies since 28 Dec, answer check on; 0.9 s and 1.7 s before it); typed on 28 Dec 2026, known questions took 0.1 s and those that need the hosted model about 2.3 s |
| T2.1 | Intent and entities from incomplete or corrected speech; multi-turn context | `dialogue/` | bench intent/entity accuracy | done (since 28 Dec 2026 `gpt-6-luna` reads longer sentences and checks each informing reply, Gemma 4 is its spare, rules take short ones and are the safety net: 95/100 on the same 100 sentences, Gemma 96 to 98; the older Groq fallback measured [87.5% (35/40) on held-out B](../bench/hybrid_results.json)) |
| T2.2 | Clarify instead of guessing which account or card | `dialogue/` + `gate/` ambiguity results | bench multi-account cases | done |
| T2.3 | Fallback for low confidence; every call ends with an answer, a completed request or a transfer | `dialogue/` call-closing logic | bench closed-call rate | done |
| T3.1 | Answer product, policy, FAQ, eligibility, rate and card-benefit questions from the KB | `kb/` fact cards: sample cards in 11 categories (savings, current, deposits, loans, MF, insurance, 3-in-1, cards, rates, FAQ, eligibility) in the repository; AU's own 152 cards on the live demo, written from all four knowledge base files, every one in five languages; en/hinglish/hi plus mr/gu drafts | `tests/test_kb_coverage.py`, `haanji kb-check` | done; AU's test cases 184/184 turns routed on AU's cards, with rules only and with the live AI, 0 invented answers |
| T3.2 | Grounded only in approved content; no invented rates or charges | `kb/` numbers come from fact cards, never from the model; the loader refuses a card whose wording has a digit outside its approved value; MF and insurance answers carry their regulatory disclaimers and never recommend a scheme | numeric grounding check (13 rate questions) | done |
| T3.3 | Recommend suitable products; say when terms depend on the customer's profile | `kb/` + `dialogue/` templates | `bench/playbooks.yaml`: 60 lines for ten specialists (first score 22/60, now 60/60) | done: each specialist asks one or two questions, then suggests or calculates |
| T4.1 | Secure mock bank interface, clearly identified as simulated | `bank_sim/` (`SIMULATED` label in API and UI) | API responses, UI banner | done |
| T4.2 | Balances, FDs, loans/EMIs, credit cards, debit card controls, transactions, relationship summary | `bank_sim/` | unit tests + bench | done |
| T4.3 | Fetch only the data the interaction needs | `gate/` per-tool field scopes | field-scope tests | done |
| T4.4 | Block card (temporary/permanent), enable/disable ECOM, POS, ATM | `bank_sim/` + `gate/` | unit tests + J3 | done |
| T4.5 | Never claim an action succeeded without a verified system outcome | receipt templates fed only by the system result | unit tests | done |
| T5.1 | Authenticate before disclosing personal information or acting | `gate/` auth tiers, lockout across calls (`gate/lockout.py`) | deny-path tests, `tests/test_security_scale.py` | done |
| T5.2 | Explicit confirmation before sensitive actions | `gate/` consent tokens bound to exact action parameters | deny-path tests | done: a yes that names another card, mode or time is read back, not obeyed |
| T5.3 | Control layer the conversational AI cannot bypass | `gate/` is the only path to `bank_sim` | architecture test + J5 attack call | done |
| T5.4 | Never request, expose or store PIN/password/CVV/OTP outside a secure flow | keypad OTP goes to the gate only; redaction | log-scan test | done |
| T5.5 | Access control, masking (no full numbers read aloud), encryption, data minimisation | `gate/masking.py`, ledger field encryption | unit tests | done: AES-256-GCM call state in transit and ledger payloads at rest (`crypto.py`, `ledger/store.py`); a call's record is readable only with that call's state; analytics can be restricted with `HAANJI_ADMIN_TOKEN` |
| T6.1 | Recognise when a human is needed; transfer to the correct department with a summary | `ledger/handoff`, agent desk UI | J4 demo | done: department and summary; a real transfer to a team member's phone worked on 27 Dec 2026 |
| T6.2 | Unique record per interaction: timestamps, intent, confirmations, system calls, outcomes, errors, escalations | `ledger/` hash chain | verify command + tamper test; signed copy in locked storage (`ops/aws/`) | done |
| T6.3 | Reporting database and analytics on unresolved needs and high-friction journeys | `ledger/` analytics + dashboard | dashboard | done: /dashboard (containment, unresolved needs, friction by journey, transfers, languages, security, latency) |
| D.1 | Demo: informational, personalised, controlled action and human-transfer journeys | J1–J4 (+ J5 attack) | demo video | done on the live streaming site; J1–J4 also finish with the AI model and speech services off |
| B.1 | Reproducible benchmark across languages and journeys, with failures and limitations | `bench/` | `bench/report.md` | done: text mode (bench/report.md) + audio mode with 8 kHz phone audio and noise (bench/audio_report.md) + whole-call mode through StreamSession with a scripted caller (bench/calls_report.md) + live mode with a model-played caller and Sarvam voices (`haanji bench --live`, bench/calls_live_report.md; first runs: pass^3 0.667 on 6 scenarios, 0 control violations, caller-model variance noted in docs/ops.md) |
| O.1 | Latency, reliability, maintainability, scale readiness, indicative cost | ledger timings, `docs/ops.md` | report | done: [ops.md](ops.md), [system-analysis.md](system-analysis.md), [business-case.md](business-case.md); load test of 50 calls, p95 0.66 s |

## Coverage of the knowledge base files (28 December 2026)

All four files were read again, line by line, against the cards. 58 cards were added: how to open each account, who may hold it, charges for a
low balance, NRI papers, current account papers, loan steps, late payment, closing papers, gold loan amount, term and charges, business loan
papers, mutual fund houses and redemption, each insurance plan type, the other credit card fees and locker rent outside metros.

- 71 new product questions and 7 follow-ups were written from AU's files before the cards were tried. First run 53 of 71 and 3 of 7; after the
  fixes 68 to 71 of 71 and 6 to 7 of 7 over four runs. The fixes were made on these same questions, so the later scores are not unseen ones.
- Where AU's files disagree, the rate sheet's figure is used. Where it does not settle it, HaanJi says that the branch must confirm (the
  monthly credit limit of the Vikaas account, the balance of the Swadesh account).
- Not in AU's files, so HaanJi says it does not know: the charge for breaking a deposit early, credit card lounge visits, nominee changes,
  branch addresses, home loan late charges.
- The Marathi and Gujarati sentences were drafted by one model and reviewed by another; a native speaker has not checked them.
