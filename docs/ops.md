# Operations, latency and indicative cost

## Latency budget (target per turn, measured in the ledger)

| Stage | Target | How |
|---|---|---|
| End-of-turn detection | 600–750 ms of silence | adaptive energy detector in the browser; Smart Turn model planned for the streaming pipeline |
| Speech-to-text | ~300–600 ms | Sarvam Saaras REST today; streaming WebSocket planned to overlap with speech |
| Engine + Policy Gate | < 5 ms p95 | measured by HaanJi-Bench (text mode) |
| Text-to-speech first audio | ~300–700 ms | Sarvam Bulbul; streaming TTS planned |

Each voice turn writes `{stt, engine, tts}` milliseconds to the ledger (`latency` events), so p50/p95 are computed from real calls rather than claimed.

## Indicative cost per call (assumptions, to verify against current price lists)

Assume a 2-minute call: ~60 s of caller speech, ~60 s of agent speech (~900 characters).

| Item | Basis | Approx. cost |
|---|---|---|
| Speech-to-text | ~₹0.49 per audio minute (Sarvam pay-as-you-go, Dec 2026 listing) | ~₹0.50 |
| Text-to-speech | Sarvam Bulbul per-character pricing | check current price list |
| Understanding | rule-based today: ₹0 | an optional language-model fallback adds a few paise per unclear turn |
| Hosting | one small container | negligible per call at demo scale |

Prices change often; `docs/ops.md` is updated when the prototype runs on the organisers' infrastructure.

## Scaling path

- The engine is stateless per request apart from the in-memory call session. Move sessions to Redis to run several API workers behind a load balancer.
- The ledger moves from SQLite to Postgres (same hash-chain scheme, one chain per day or per shard).
- The voice layer moves to a streaming pipeline (Pipecat or LiveKit Agents) with SIP for real phone numbers.
- Rate limits per caller number and per IP; timeouts and retries on speech providers with a browser or human fallback.

## Reliability rules

- If speech-to-text fails, the call continues with typed input or browser speech; nothing is guessed.
- If the core banking call fails, the agent says nothing changed and transfers with context.
- If text-to-speech fails, the reply is still shown and spoken by the browser.

## Security and data handling

- Synthetic data only; the AU data package stays in `data/private/` (gitignored) and a pre-commit hook blocks it and `.env`.
- Secrets come from environment variables; nothing is logged in clear.
- The ledger stores redacted text and last-4 digits only; OTPs are compared as HMACs and never stored.
