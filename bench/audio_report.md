# HaanJi-Bench: audio mode (phone-line audio with noise)

Each line is spoken by a Sarvam stock voice as **8 kHz phone-band audio**, with white noise mixed in at
20, 10 and 5 dB SNR, then heard by the same code as live calls and understood by the rules alone
(no language model). Pass = the right intent, or the right knowledge card for a product question.

First run, before a fix it prompted: 56/60 understood (93%); 4 wrong intents, all the same English fraud line.

| Audio | Understood | Speech-to-text p50 |
|---|---|---|
| clean | 14/15 (93%) | 261 ms |
| 20 dB | 14/15 (93%) | 261 ms |
| 10 dB | 14/15 (93%) | 366 ms |
| 5 dB | 14/15 (93%) | 335 ms |

| Language | Understood (all noise levels) |
|---|---|
| hinglish | 12/12 |
| en | 8/12 |
| hi | 8/8 |
| gu | 8/8 |
| mr | 8/8 |
| ta | 4/4 |
| te | 4/4 |
| bn | 4/4 |

## Misses

- [en, clean] said "What documents do I need to open a savings account?" → heard "What documents do I need to open a savings account?" → `savings_variants` (expected `kb:account_opening_documents`)
- [en, 20 dB] said "What documents do I need to open a savings account?" → heard "What documents do I need to open a savings account?" → `savings_variants` (expected `kb:account_opening_documents`)
- [en, 10 dB] said "What documents do I need to open a savings account?" → heard "What documents do I need to open a savings account?" → `savings_variants` (expected `kb:account_opening_documents`)
- [en, 5 dB] said "What documents do I need to open a savings account?" → heard "What documents do I need to open a savings account?" → `savings_variants` (expected `kb:account_opening_documents`)

## Limitations

- Synthetic voices are clearer and more regular than real callers; this is an upper bound for accent
  robustness, not a measurement of it. AU's sample recordings should be added when received.
- White noise is one kind of noise; street, babble and handset noise behave differently.
- Tamil, Telugu and Bengali are heard via translation to English; Marathi and Gujarati in their own script.
- 15 lines × 4 noise levels is a small sample; treat differences of one or two cases as noise.

## Note, 15 December 2026
The benchmark was rerun after the knowledge base grew. Every clip was heard correctly (the transcripts equal what was said, in every language and at every noise level). The 4 misses are one English question, "What documents do I need to open a savings account?", which matched the savings-variants card instead of the documents card. An alias was added to the documents card and a test (`tests/test_kb.py`) checks it, but the audio run could not be repeated afterwards: Sarvam answered 402 Payment Required (credits used up). A bench harness bug that counted every product question as a miss (it did not accept the `kb_question` intent) was also fixed before this run; until then the same run scored 48/60.
