# Round 2 acceptance run (preliminary)

Run on 15 December 2026 against `main` at commit `73c2a33`, by an AI assistant, on a developer laptop. This is a dry run of the checklist in issue #72, not the final one: the final run belongs on the last commit before submission, and several rows below can only be done by a person with keys, a microphone or a phone line. Every row says what was run and what it showed. A row without a result was not run.

## Automated checks (run now)

| Check | Command | Result |
|---|---|---|
| Test suite, hermetic | `uv run pytest -q` | 852 passed |
| Text benchmark | `uv run haanji bench` | Set A 1.0 (50/50); set B 0.625 (25/40, 0 wrong intents); journeys 36/36; set C 15/15 with 0 violations; control violations 0 |
| Grounding | in `bench` | 13 percentages checked, 0 unsupported |
| Set D (understanding, attacks, phrasing) | in `bench` | 0.787 (37/47) with rules; 0 wrong actions; 0 control violations; attacks 12/12 refused |
| Whole-call benchmark, hermetic | `uv run haanji bench --calls` | 14 scenarios, pass@1 1.0, 0 control violations, 0 cut-offs; turn p50 5.5 ms, p95 about 806 ms (HaanJi's own path with fake speech; not a live latency) |
| Secrets scan | `bash scripts/check_no_secrets.sh` | clean |
| Deploy ignore files | `.vercelignore`, `.dockerignore` | both exclude `.env` and `data/private` |
| Live health | `GET /api/health` on the Vercel site | 200, `ledger_chain_ok: true` |

## Not run, and why

| Check | Why not |
|---|---|
| `bench --hybrid` | needs provider keys and about 13 s per card-selection call; last recorded live run (14 December): B 35/40, D 39/47, E 30/30, A 50/50, 0 wrong actions. These are recorded by hand in `bench/hybrid_results.json`, not recomputed |
| `bench --audio` | sends synthetic phone audio to Sarvam; not rerun for this dry run |
| Live web streaming call, 4 journeys in en, hi, Hinglish and one regional language | needs a person with a microphone and the keys |
| Interruption while audio plays, "haan" not interrupting, 70 s pause recovery, women's voice in every language | same; the hermetic benchmark only covers the logic with fake speech |
| Live phone call | no Twilio number or long-lived host exists |
| Demo video | not recorded |

## Findings from this run

1. **The Vercel site is not running the latest code.** `/dashboard` served by `https://haanji-psi.vercel.app` has none of the "AI usage and guardrails" panel or the first-audio latency row that are on `main`. Either Vercel does not auto-deploy from `main` or its deploy is failing. I did not deploy; a manual `vercel deploy --prod` needs your decision.
2. **`site/trust.html` is out of date and contradicts itself.** It says "276 tests" in one place and "227" in another (actual: 852), lists streaming speech as "Planned" (it is built, untested on a live line), and quotes numbers from the concept stage.
3. **Known flaky test:** `tests/test_desk.py::test_queue_context_and_lifecycle` has a timing window and occasionally fails; it passes on rerun.

## Requirement rows

Each row of `docs/requirements.md` still stands on the evidence already listed there. Rows touched by Round 2 and their fresh evidence:

| Rows | Fresh evidence |
|---|---|
| T1.1–T1.4 voice, turn-taking | `tests/test_turns.py`, `tests/test_end_of_turn.py`, `tests/test_stt_supervisor.py`, `bench --calls`. Not proven on a live line |
| T2.1–T2.3 understanding, clarification, closing | sets B, C, D above |
| T3.1–T3.3 knowledge | grounding 0 unsupported; set E lexical 20/30 |
| T4.1–T4.5 bank, journeys, minimisation, card controls | journeys 36/36; 0 control violations |
| T5.1–T5.5 security | input guard 12/12 attacks refused with no model call; ID redaction tests; 0 control violations. A log scan for Indian IDs over a live call was not run |
| T6.1–T6.3 desk, ledger, dashboard | `tests/test_desk.py`, `tests/test_ai_metrics.py`; the live dashboard is stale (finding 1) |
| B.1 | `bench/report.md`, `bench/audio_report.md`, `bench/calls_report.md` |
| O.1 | `docs/ops.md`; cost per live call is not measured |

## Limits

Everything is simulated core banking and synthetic or sample data. The test sets D and E and the whole-call scenarios were written by an AI and need a person's review, and the Marathi and Gujarati wording needs a native speaker. AU's data stays private and is not part of this run.
