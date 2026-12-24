# Round 2 acceptance run (final)

Run on 18 December 2026 against `main` at commit `ab13ca6` plus this branch, by an AI assistant on a developer laptop, for issue #72. Each row gives the command, or what was checked, and the result. The dry run of 15 December is in git history.

## AU's Use Case 3 package

The package is the source of truth. Every file was checked against the project.

| Check | Result |
|---|---|
| All 10 package files against the private copy the project uses (`data/private/au_package/`) | byte-identical (SHA-256) |
| Brief | re-read in full; every objective, MVP stage, functional expectation, guardrail and deliverable maps to a row below |
| Data sheet, `Customer_Master` | 100 of 100 customers imported. The 30 columns match the 30 fields in AU's data dictionary. |
| Data sheet, `Acct Debit card Mapping` | 79 of 79 debit cards follow AU's account-type-to-card mapping. The 21 customers with no debit card and the 25 credit cards with no type are blank in AU's sheet too. |
| Data sheet, `Last_5_Transactions` | 1,742 rows imported, all in use. The simulated bank's date is 31 Dec 2026, the last date in AU's sheet, so the 84 rows dated 15–31 Dec 2026 are included (until #167 the date was 14 Dec and they were hidden). Due dates and FD maturities before 31 Dec count as passed. |
| Test Cases document | every customer sentence (287) is in the private test file; the only two not found are the agent's own example lines in case A. `haanji bench-au`: **184/184** turns routed correctly, 0 references to a product the caller doesn't have. |
| Knowledge base: 3 documents and the 23 April 2026 rate sheet | Every figure in every card traces to AU's text. Five product areas had no card and were added in #162: loan against vehicle; commercial vehicle, tractor and equipment loans; term loan and lease rental discounting; NRI premium programs; professional programs. A row-by-row pass over the rate sheet added ten more in #166: the 15–18 and 36–45 month deposit bands, deposits from ₹1 crore to ₹3 crore, the Green and COVID Shield deposits, NRE and NRO deposits, FCNR deposits, education, consumer durable and commercial banking loans, credit and debit card forex markups, the other credit card charges, and drafts. That makes 67 cards. |
| Knowledge base: conflicts inside AU's documents | the NRI Platinum World section says "up to 3 family accounts" in one place and "Up to 4 Members" in a table. The card leaves the number out. |
| Recordings | compared earlier (#134); decision recorded there |

## Automated checks

| Check | Command | Result |
|---|---|---|
| Test suite, hermetic | `uv run pytest -q` | **1004 passed**, 7 skipped |
| Text benchmark | `uv run haanji bench` | journeys **36/36**, set C **15/15**, control violations **0**, set A 50/50, set B 25/40 with 0 wrong intents, set D 37/47 with 0 wrong actions and 0 violations, card selection (lexical) 21/30 |
| Grounding | in `bench` | 0 unsupported numbers |
| Model fallback | `uv run haanji bench --hybrid` | A 50/50; B 34/40, 1 wrong intent; D 38/47, 0 wrong actions, 0 violations; card selection 28/30, with 6 model timeouts that fell back safely, 0 wrong-topic answers and 0 unsupported numbers. The 14 Dec run scored B 35/40, D 39/47 and E 30/30. The model's results vary between runs, and its errors were never wrong actions. |
| Phone audio | `uv run haanji bench --audio` | **60/60** understood, 8 languages, clean to 5 dB noise; recognition 237–325 ms |
| Whole calls | `uv run haanji bench --calls` | 26 scenarios × 3 tries, pass@1 **1.0**, pass^3 **1.0**, 0 violations, 0 cut-offs, turn p95 806 ms |
| End-of-turn hold | `uv run haanji bench --pauses` | false cuts 16.7% with the hold (100% without); 5.0% held when the caller had finished |
| Secrets scan | `bash scripts/check_no_secrets.sh` | clean |
| Deploy ignore files | `.vercelignore`, `.dockerignore` | both exclude `.env` and `data/private` |

## Live checks

| Check | Result |
|---|---|
| Live site pages | `/`, `/call`, `/trust`, `/insights`, `/dashboard`, `/desk`, `/api/health` all 200. Health: `ledger_chain_ok: true`, `ledger_store: postgres`, `core_banking: SIMULATED`. |
| Private files on the live site | `/data/private/*` and `/.env` return 404 |
| Demo video link | 200 |
| Live text and voice turns on the site, 17 Dec | greeting, "Yes", card block with verification, "absolutely" to a transfer, FD rate, account-opening documents: all correct |
| Real phone calls through Twilio, 17 Dec | 10 sessions on 5 answered calls ([real-calls.md](real-calls.md)). 12 interruptions handled, 9 backchannels ("haan") correctly not treated as interruptions, replies in Hinglish, English and Hindi, verification by card digits, a one-time code sent by SMS, 3 transfers. Replies began a median 0.62 s after the end of the caller's turn was detected. The ledger chain verifies. |
| Fixes from the real calls | #156, #158, #159 (off-script replies, yes-words, wrong language guess, Punjabi number words, background talk) |

## Requirement rows (`docs/requirements.md`)

| Rows | Fresh evidence from this run |
|---|---|
| T1.1–T1.4 voice | audio 60/60; whole calls 26/26 with 0 cut-offs; real phone calls with barge-in and backchannels; hold false cuts 16.7% |
| T2.1–T2.3 understanding | sets A, B and D above; every scripted call closes (36/36); clarification journeys in set C |
| T3.1–T3.3 knowledge | 67 AU cards, every figure traced; 0 unsupported numbers; `tests/test_au_product_routing.py`, `tests/test_au_rate_sheet_coverage.py` |
| T4.1–T4.5 bank | SIMULATED label in health and UI; AU cases 184/184; control and no-false-success journeys in sets J and C |
| T5.1–T5.5 controls | 0 control violations in every benchmark; ID-redaction and never-secrets tests in the suite; the one-time code goes by SMS and the keypad, never to speech, the model or the logs |
| T6.1–T6.3 escalation and audit | transfers with a summary in the benchmark and on real calls; hash chain verified on the live site and the phone ledger; `/dashboard` and `/desk` load |
| D.1, B.1, O.1 | all four MVP journeys on the live site; reports in `bench/`; `docs/ops.md` |

## Not done, and why

| Item | Why |
|---|---|
| A card block completed end to end on a real phone call | the calls reached the one-time code; the block itself was proven on the web call and in the benchmarks |
| Live transfer to a customer-care number | built and tested in code; no care number is set (`HAANJI_CARE_NUMBER`) |
| 70 s pause recovery, women's voice in every language, by ear | needs a person listening (#55, #103) |
| Native-speaker review of Marathi and Gujarati | needs a native speaker (#102) |
| New demo video | #66 |

## Found and fixed during this run

1. "Do you give term loans for machinery?" was read as "are you a machine?" (#162).
2. "meri gaadi par loan mil sakta hai kya" was read as the caller's own loan (#162).
3. `haanji bench --hybrid` crashed at the card-selection step: `os` was not imported (this branch).
4. The README, PRD and trust page still said 182/182 AU cases and 52 cards (this branch).
