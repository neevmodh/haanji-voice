# HaanJi v2: what we learned from other banks and benchmarks, and what we changed

v1 works end to end (113 tests, 29/29 scripted journeys, 0 control violations). For v2 we looked at what deployed bank assistants and recent voice-agent research do, and fixed the places where HaanJi would fall short on a real phone line.

## What others do (Dec 2026 scan)

| Who | What stands out | What we take from it |
|---|---|---|
| Axis Bank *Aha!* | English, Hindi and Hinglish voice at high daily volume ([Exotel](https://exotel.com/blog/hinglish-conversational-ai-benchmarks-for-indian-banks/)) | Hinglish is the baseline. We already mirror it per turn. |
| Federal Bank *Feddy* | reported 14 Indian languages via Bhashini ([Ringg](https://www.ringg.ai/blog/best-voice-ai-agents-for-banking)) | A regional bank's callers aren't only Hindi speakers. **v2 adds Indian languages beyond Hindi.** |
| HDFC *EVA*, ICICI *iPal*, Kotak *Keya*, SBI *SIA* | chat- or app-first assistants; Keya is voice in English and Hindi ([Convin](https://convin.ai/blog/ai-agent-conversational-ai-banks), [Banking News AI](https://www.bankingnewsai.com/ai-customer-service-in-banking)) | Few inbound *phone* agents take actions. Ours does, so the safety story matters most. |
| Bank of America *Erica* | tightly controlled guardrails: agents stay within their runtime and can't chain several tasks on their own; personal data is masked in stored transcripts; voice kept for a fixed retention period ([CIO Dive](https://www.ciodive.com/news/bank-of-america-capital-one-manage-ai-costs/873112/), [Erica FAQ](https://info.bankofamerica.com/en/digital-banking/erica)) | Already true in HaanJi: one gated action per confirmation, and the ledger is redacted. **v2 adds a written retention policy.** |
| Voice biometrics patents and products | used as *one* layer, never the only factor | We keep knowledge factor + keypad OTP and list voice biometrics as a future layer. |
| Evaluation research: τ-Multilingual, Full-Duplex-Bench-v3, TAU-Voice; vendor guides from Hamming and Dasha | task success checked against **system state**, not the agent's claim; p95 latency from end of speech to first audio; **how fast the agent stops when interrupted**; robustness to disfluency ([τ-Multilingual](https://arxiv.org/pdf/2609.35820), [FDB-v3](https://arxiv.org/pdf/2604.04847), [Hamming](https://hamming.ai/resources/voice-agent-evaluation-metrics-guide), [Dasha](https://dasha.ai/blog/voice-agent-evaluation-metrics)) | Our auditor already checks system state. **v2 adds a held-out noisy-speech set, per-language scores and barge-in stop time.** |
| Speech stack: Sarvam Saaras v4 | 22 Indian languages + Indian English; modes `transcribe`, `translate` (to English), `translit`, `codemix` ([Sarvam](https://www.sarvam.ai/apis/speech-to-text), [docs](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras)) | One speech model hears every language. `translate` mode gives a single understanding path for languages we have no rules for. |

Most bank-assistant numbers above come from vendor blogs, not audited disclosures. We use them as direction, not as facts to quote in the pitch.

## Gaps in v1 that a real call would hit

1. **Spoken digits.** On a phone, callers *say* "one three six two", "ek teen chhe do", "double five" or "१३६२". v1 understood only typed digits.
2. **Only three languages.** AU's footprint is Rajasthan, Gujarat, Maharashtra, Madhya Pradesh, Punjab and beyond. A Gujarati or Marathi speaker got Hindi or English back.
3. **Self-written test set.** 100% on our own cases proves little. We need held-out, messy, ASR-like input.
4. **Dead air during lookups** in server voice mode.
5. **No retention policy.**

## v2 changes (one PR each)

| # | Change | How it's checked |
|---|---|---|
| 1 | **Spoken-number understanding**: digits said as words in English, Hindi (Roman and Devanagari), Gujarati and Marathi, "double/triple", native-script numerals (१२३, ૧૨૩) | unit tests and journey tests that verify with spoken digits |
| 2 | **Language registry + script detection** for 11 languages (en, hi, Hinglish, gu, mr, pa, bn, ta, te, kn, ml, or); the caller's language comes from the script, Marathi markers and the speech model's language tag; speech codes for Saaras and Bulbul | unit tests |
| 3 | **Regional language packs**: Gujarati and Marathi reply packs (drafts pending native review) with a fallback chain; native keywords for the core journeys; yes/no consent words in all 11 languages; other languages are understood through Saaras `translate` mode | journey tests in Gujarati and Marathi; consent tests per language |
| 4 | **HaanJi-Bench v2**: a held-out robustness set written separately from the rules (fillers, misspellings, spoken digits, mixed scripts, polite padding), with scores per language and per perturbation type, reported next to the original set | `haanji bench` report |
| 5 | **Filler while looking up** ("Ek second, dekh rahi hoon…") played at once in server voice mode, plus barge-in stop time measured in the browser | manual + latency events |
| 6 | **Privacy and retention policy**: what is stored, for how long, how it is masked | docs |

## Safety rules that don't change

- Language packs only change *wording*. Amounts, card endings and reference IDs are always filled in by code from system data, never translated or generated.
- Consent still comes from a deterministic yes/no check on the caller's words, in their language.
- A language with no reviewed pack gets the nearest reviewed language (Hindi or English) rather than a machine-made sentence in a sensitive turn.
