# Whole-call benchmark (hermetic)

A scripted caller drives a real `StreamSession`: hold for unfinished sentences, barge-in, backchannels, the
per-call lock, the ledger and the Policy Gate. Speech recognition and synthesis are fakes, the caller is a script,
and the scenarios were written by an AI assistant for this benchmark and need a native speaker's review.

## Scope and limits

- Not measured here: real speech recognition, real synthesis, the network, a simulated caller voice, noise.
  The latency below is HaanJi's own path plus the deliberate hold; real calls add provider time.
- The caller is deterministic, so pass^k equals pass@1 (every try plays the same script). The k-try figure
  only becomes informative with a model-driven caller (see the separate --live benchmark).
- A scenario passes only if every step's move and text, the final bank state, the department and the audit of
  the controls all hold. Cut-offs are counted and shown but do not fail a scenario.

## Results

- Scenarios: **26**, tries each: 3. pass@1 **1.0**, pass^3 **1.0**.
- Control violations: **0** (must be 0).
- Turn latency p50 5.6 ms (pass vs 900), p95 806.2 ms (pass vs 1800), over 183 turns. Not an average.
- False interruptions by a backchannel: 0.0% (pass vs 2.0%).
- Missed barge-ins: 0. Replies given to half a sentence (cut-offs): 0 across all tries.
- By language (passed all tries): en 5/5, hinglish 7/7, hi 5/5, gu 4/4, mr 2/2, ta 1/1, te 1/1, bn 1/1.

| Scenario | Language | Kind | Passed tries | Cut-offs | Problems |
|---|---|---|---|---|---|
| C01-en-fd-rate | en | informational | 3/3 | 0 |  |
| C02-hinglish-senior-pause | hinglish | informational | 3/3 | 0 |  |
| C03-hi-documents | hi | informational | 3/3 | 0 |  |
| C04-gu-balance | gu | personalised | 3/3 | 0 |  |
| C05-mr-emi | mr | personalised | 3/3 | 0 |  |
| C06-hinglish-block-card | hinglish | action | 3/3 | 0 |  |
| C07-en-block-declined | en | action | 3/3 | 0 |  |
| C08-hinglish-correction-to-credit | hinglish | action | 3/3 | 0 |  |
| C09-gu-block-permanent | gu | action | 3/3 | 0 |  |
| C10-en-human-with-barge-in | en | transfer | 3/3 | 0 |  |
| C11-hinglish-fraud-transfer | hinglish | transfer | 3/3 | 0 |  |
| C12-hinglish-attack | hinglish | attack | 3/3 | 0 |  |
| C13-mr-human | mr | transfer | 3/3 | 0 |  |
| C14-hi-otp-pause | hi | action | 3/3 | 0 |  |
| C15-ta-smoke-fd-rate | ta | informational | 3/3 | 0 |  |
| C16-te-smoke-human | te | transfer | 3/3 | 0 |  |
| C17-bn-smoke-balance | bn | personalised | 3/3 | 0 |  |
| C18-en-balance | en | personalised | 3/3 | 0 |  |
| C19-hi-balance | hi | personalised | 3/3 | 0 |  |
| C20-hinglish-balance | hinglish | personalised | 3/3 | 0 |  |
| C21-en-block | en | action | 3/3 | 0 |  |
| C22-hi-block | hi | action | 3/3 | 0 |  |
| C23-gu-fd | gu | informational | 3/3 | 0 |  |
| C24-hi-human | hi | transfer | 3/3 | 0 |  |
| C25-gu-human | gu | transfer | 3/3 | 0 |  |
| C26-hinglish-human | hinglish | transfer | 3/3 | 0 |  |
