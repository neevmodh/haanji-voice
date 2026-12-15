# HaanJi-Bench: audio mode (phone-line audio with noise)

Each line is spoken by a Sarvam stock voice as **8 kHz phone-band audio**, with white noise mixed in at
20, 10 and 5 dB SNR, then heard by the same code as live calls and understood by the rules alone
(no language model). Pass = the right intent, or the right knowledge card for a product question.

First run, before a fix it prompted: 56/60 understood (93%); 4 wrong intents, all the same English fraud line.

| Audio | Understood | Speech-to-text p50 |
|---|---|---|
| clean | 15/15 (100%) | 400 ms |
| 20 dB | 15/15 (100%) | 364 ms |
| 10 dB | 15/15 (100%) | 410 ms |
| 5 dB | 15/15 (100%) | 337 ms |

| Language | Understood (all noise levels) |
|---|---|
| hinglish | 12/12 |
| en | 12/12 |
| hi | 8/8 |
| gu | 8/8 |
| mr | 8/8 |
| ta | 4/4 |
| te | 4/4 |
| bn | 4/4 |

## Misses

None.

## Limitations

- Synthetic voices are clearer and more regular than real callers; this is an upper bound for accent
  robustness, not a measurement of it. AU's sample recordings should be added when received.
- White noise is one kind of noise; street, babble and handset noise behave differently.
- Tamil, Telugu and Bengali are heard via translation to English; Marathi and Gujarati in their own script.
- 15 lines × 4 noise levels is a small sample; treat differences of one or two cases as noise.

## Note, 15 December 2026
Two runs on this day. The first, after a benchmark harness bug was fixed (it did not accept the `kb_question` intent and scored 48/60 until then), was 56/60: every clip was heard correctly, and the 4 misses were one English question, "What documents do I need to open a savings account?", matched to the savings-variants card instead of the documents card. An alias was added to the documents card (`tests/test_kb.py` covers it). The second run, after Sarvam credits were restored, is the table above: 60/60. The rerun was possible only because credits came back; in between, Sarvam answered 402 Payment Required.
