# Round 2 research notes

What we read before changing the system in December 2026, what we took from it and what we did not. These notes come from the research comments in issues #52 to #72. The links were collected on 11 December 2026 and were not all reopened when this page was written. Where a claim comes from a vendor's own page, it says so.

| Brief task | Question | What we read | What we did with it |
|---|---|---|---|
| T1 turn-taking | When has the caller finished? | Pipecat Smart Turn v3.2 (BSD-2, ONNX, about 12 ms on CPU, trained on 23 languages including Hindi and Marathi, per its authors); LiveKit's turn detector (14 languages including Hindi); TEN Turn Detection (English and Chinese only); Kyutai Unmute's semantic VAD (English and French only) | A text hold now (#63). Smart Turn is wired behind `HAANJI_SMART_TURN` but not fed audio and not measured. Neither it nor LiveKit covers Tamil, Telugu or Bengali, so those get the text hold only. TEN and Unmute were ruled out on language |
| T1 interruption | Which sounds should not stop the agent? | Sarvam's LiveKit production guide (vendor page): upsample phone audio to 16 kHz, hold longer while digits are read, set targets for latency and false interruptions | Backchannel, echo and negative-word handling (#53); 16 kHz upsampling (#64, unmeasured); 0.8 s hold while digits are expected (#63) |
| T1 voice | Faster first audio | Sarvam streaming TTS over WebSocket | Planned, needs a live key (#57) |
| T2, T5 understanding and safety | How much should a model decide? | Rasa CALM (the model reads the caller, code runs the flow); NVIDIA NeMo Guardrails (input, dialogue, retrieval, execution and output rails) | The design rule in #67: the model understands and phrases, code decides and supplies every fact. Rails mapped in `docs/architecture.md`. Nothing copied |
| T3 knowledge | How to pick the right card? | Retrieval alone matched on shared words; our set E showed the failure | A model picks a card or "none" from the whole index (#62); lexical stays as the fallback |
| T5 secrets | Which identifiers must never be stored? | Indian ID formats: PAN, Aadhaar (Verhoeff checksum), voter ID, passport, UPI, email | Masking before any model or log (#69) |
| T6 handoff | What does a good summary hold? | Microsoft's call-center-ai stores a per-call summary | A summary built from the ledger rather than a model is proposed, not built |
| B.1 benchmark | How do others test voice agents? | Sierra's tau-bench and tau2-bench (a simulated user, graded on the final database state, pass^k, G.711 8 kHz audio); ServiceNow's EVA (a cascade caller, task completion, faithfulness, speech fidelity, turn-taking) | `bench/calls.yaml` and `bench_calls.py` copy the grading ideas with a scripted caller. The live simulated-caller mode is not built (#70) |
| Operations | What to measure and how | Sarvam's published targets (turn p50 under 900 ms good, p95 under 1.8 s; transcription p95 under 400 ms; TTS first byte p95 under 350 ms; false interruptions under 2%); Langfuse with Pipecat for tracing | Percentiles on the dashboard (#65). Tracing not built |
| Privacy | How do banks treat voice records? | Bank of America's Erica FAQ: fixed retention, masked transcripts | Masking at write time and a proposed retention in `docs/privacy.md` |

## What we did not use
- Full speech-to-speech models: out of scope for a prototype that must be audited turn by turn.
- Prosody or naturalness scoring: EVA's authors report low agreement between audio-model judges and people, so we make no such claim.
- A translated English benchmark: EVA flagged that as a limit for Hindi, so our scenarios are written in each language (they still need native review).

## Open questions
- Does 16 kHz upsampling actually help on a real phone line? Unmeasured.
- Does Smart Turn beat the text hold on our callers? Unmeasured.
- Which provider's data-retention terms apply when AU's data goes to a speech or language provider? Not checked.
