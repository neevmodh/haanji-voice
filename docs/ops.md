# Operations, latency and indicative cost

## Latency budget (target per turn, measured in the ledger)

| Stage | Target | How |
|---|---|---|
| End-of-turn detection | 500 ms of silence, about 800 ms with the service's own time | streaming mode: server-side voice-activity detection in Sarvam's realtime speech-to-text (`silence_duration_ms`); turn-based mode: adaptive energy detector in the browser |
| Speech-to-text | overlaps with speech | streaming mode (`/api/calls/{id}/stream`, phone line); turn-based REST on serverless hosts |
| Engine + Policy Gate | < 5 ms p95 | measured by HaanJi-Bench (text mode) |
| Text-to-speech first audio | ~300–700 ms | Sarvam Bulbul, first sentence spoken while the rest is synthesized |

Streaming turns write `first_audio_ms` (end of turn reported → first audio queued), `since_last_word_ms` (the caller's last words → first audio queued) and `barge_in_server_ms` (interruption heard → stop sent); the dashboard shows p50/p95 for both. HaanJi counts as speaking until its audio has *played*, not until it was sent: Twilio echoes a `mark` per sentence and the browser sends `played`, and a lost acknowledgement gives up after the estimated audio length plus 1 s. So `barge_in_server_ms` now covers interruptions during playback too, not only during synthesis. `tts_cancelled` (a `voice_metric`) counts the sentences a barge-in cut off before the caller heard them. Turn-based turns write `{stt, engine, tts}` milliseconds to the ledger (`latency` events), so p50/p95 are computed from real calls rather than claimed.

## Indicative cost per call (list prices of 25 December 2026)

Assume a 2-minute call: ~60 s of caller speech, ~60 s of agent speech (~900 characters).

| Item | Basis | Approx. cost |
|---|---|---|
| Speech-to-text | ~₹0.49 per audio minute (Sarvam pay-as-you-go, Dec 2026 listing) | ~₹0.50 |
| Text-to-speech | Bulbul V4 Flash, ₹2.00 per 1,000 characters (Sarvam list, 25 Dec 2026) | ~₹1.80 |
| Understanding | rule-based today: ₹0 | an optional language-model fallback adds a few paise per unclear turn |
| Hosting | one small container | negligible per call at demo scale |

Our own scripted calls of 0.6 to 1.5 minutes come to ₹1.10 to ₹2.90 for speech. The phone line, support and people are extra; the [business case](business-case.md) compares full costs.

## Scaling path

- Two servers, two PostgreSQL databases and Valkey are built and tested, and off by default: see [scale.md](scale.md). Who receives which data: [vendors.md](vendors.md).
- `haanji cost` works out what the AI of each stored voice call cost at list prices (`backend/haanji/ledger/prices.yaml`) and marks calls above ₹2 a minute. On 37 of our own calls since 25 December 2026: ₹1.98 a minute, ₹5.81 a call; 31 calls were above ₹2, mostly short ones. On 60 calls until 29 December: ₹2.24 a minute, ₹5.79 a call, 50 above ₹2. An estimate, not a bill.
- Backup of the AWS server: `ops/aws/setup_backup.sh` makes the private bucket and CloudTrail; `haanji-backup.timer` copies the database and recordings, still encrypted, every night at 03:10 IST. Copies are deleted after 7 days. The first one was restored on 28 December 2026: 17,604 records, chain unbroken.
- Streaming voice and the Twilio phone adapter (`/telephony/twilio/*`) run on a long-lived host: build the `Dockerfile` and point the carrier's webhook at `https://<host>/telephony/twilio/voice`. Set `TWILIO_AUTH_TOKEN` so the webhook rejects unsigned requests.

**Render (an alternative, not used now).** The live site runs on one AWS server in Mumbai. `render.yaml` is a Blueprint: in Render choose New → Blueprint, pick this repo, paste `SARVAM_API_KEY` and `TWILIO_AUTH_TOKEN` when asked (the state key and staff token are generated). Use the Starter plan: the free plan sleeps and would drop the first call. The ledger lives in `/tmp` there, so it resets on each deploy until a shared database is added.
- Rate limits per caller number and per IP; timeouts and retries on speech providers with a browser or human fallback.

## Reliability rules

- If speech-to-text fails, the call continues with typed input or browser speech; nothing is guessed.
- If the core banking call fails, the agent says nothing changed and transfers with context.
- If text-to-speech fails, the reply is still shown and spoken by the browser.

## Security and data handling

- The repository, tests and benchmarks use synthetic data. AU's package stays in `data/private/` (gitignored; a pre-commit hook blocks it and `.env`). The live site on AWS reads files derived from it, which are copied to the server only and mounted read-only. Since 2 January 2027 the public site runs on Vercel again. To deploy there, temporarily allow `data/private/au_bank.json` and `data/private/au_fact_cards.yaml` in `.vercelignore` (do not commit that change), set `HAANJI_BANK_DATA` and `HAANJI_KB` to those paths in Vercel, deploy, then restore `.vercelignore`. Without that, a deploy serves the synthetic data.
- Secrets come from environment variables; nothing is logged in clear.
- The ledger stores redacted text and last-4 digits only; OTPs are compared as HMACs and never stored.

## Measured: live voice round trip (8 Dec 2026)

`scripts/voice_roundtrip.py` makes Sarvam speak a caller's question in 8 languages with different stock voices, then sends the audio through HaanJi's real voice turn. One run from a laptop in India:

| Caller language | Heard correctly | Answer | STT | Engine | TTS | Total |
|---|---|---|---|---|---|---|
| Hinglish | yes | senior FD 7.75% | 327 ms | 44 ms | 817 ms | 1.2 s |
| English | yes | documents | 241 ms | 34 ms | 1008 ms | 1.3 s |
| Hindi | yes (Roman script) | asks to verify before blocking | 267 ms | 5 ms | 748 ms | 1.0 s |
| Gujarati | yes | senior FD 7.75% in Gujarati* | 482 ms | 26 ms | 778 ms | 1.3 s |
| Marathi | yes | documents in Marathi | 525 ms | 30 ms | 713 ms | 1.3 s |
| Tamil / Telugu / Bengali | yes, via translation to English | answered in English, with an offer of a same-language agent | 450–565 ms | <50 ms | ~1.6 s | 2.1–2.2 s |

\*The first run quoted the general rate (7.25%), because speech-to-text spelled "senior" as સીનિયર and the knowledge base only knew સિનિયર. Fixed by treating long and short i/u as the same in both scripts, with a regression test.

Text-to-speech is the biggest share of each turn. Next steps: synthesize the first sentence while the rest is prepared, and use streaming speech-to-text and text-to-speech so they overlap with the caller's speech.

## Measured: language-model fallback (8 Dec 2026)

`uv run haanji bench --hybrid` with Groq `openai/gpt-oss-120b` (`LLM_REASONING_EFFORT=low`), called only for turns the rules and concepts couldn't place:

| Set | Rules + concepts | + language model | Wrong intents |
|---|---|---|---|
| Held-out A | 100% | 100% | 0 |
| **Held-out B** (never used for tuning) | 55% | **98%** (39/40) | 1 |

The one wrong intent: "fd ka paisa kab milega" ("when will I get my FD money") was read as *how much will my FD pay* (`fd_maturity_amount`) instead of *my FD details* (`fd_info`). Both are read-only, both require verification first, and the label itself is debatable. The model took a median of 668 ms per unclear turn (2.9 s worst) on the free tier. The spoken filler covers that wait. Free-tier rate limits are handled with one quick retry; if that fails, HaanJi asks the caller to repeat.

The model only proposes an intent. It sees the redacted sentence, never customer data, and its output passes the same strict validation and Policy Gate as the rules.

## Measured: first-sentence speech (8 Dec 2026, second run)

HaanJi now synthesizes only the first sentence before speaking. The browser fetches the rest while that plays, and barge-in cancels both. The language model is consulted only when neither the rules nor the approved knowledge base recognise the sentence. On the first hybrid run, product questions had waited up to 3.6 s for it.

| Caller language | Time to first audio, before | After |
|---|---|---|
| Hinglish / English / Hindi | 1.0–1.3 s | **0.4–1.1 s** |
| Gujarati / Marathi | 1.3 s | **1.1–1.2 s** |
| Tamil / Telugu / Bengali (via translation) | 2.1–2.2 s | **1.0–1.2 s** |

Speech-to-text time grows with the length of the caller's sentence, and the time to first audio grows with the length of HaanJi's first sentence. Both scale with the length of the speech; the engine itself stays under 70 ms.

## Measured: live site (Vercel, 8 Dec 2026)

A spoken call against https://haanji-psi.vercel.app (Sarvam voice reading the caller's lines, sent to `/speak` the way the browser does):

| | Function in US East (default) | Function in Mumbai (`regions: bom1`) |
|---|---|---|
| Voice turn, request to reply audio | 2.7–2.9 s | **0.8–1.4 s** (1.4 s includes a cold start) |

Sarvam is in India, so a US function crossed the ocean twice per turn. The same run found that a digits-only turn ("paanch paanch chhe aath") switched replies to English. It now keeps the caller's language, and a regression test covers it.

## Speech-to-text socket and quiet callers
- `SttSupervisor` owns the realtime speech-to-text socket for each streaming call (browser and phone). Sarvam closes it after 60 s without speech, at the 30-minute limit and on transient errors (`1008`, `1011`, `1013`); those, and a dropped network, are reopened with the caller's language so far. Waits are 0.5 s, 1 s, 2 s, at most 3 tries a minute (ledger: `voice_metric stt_reconnect`). The last 2 s of caller audio is kept during a reconnect and sent first. Recoverable `error` events are logged as `stt_error`; they no longer end the call.
- `1003` (auth, quota, rate limit), `4000` (bad parameters) and running out of retries: HaanJi says one line (`stt_unavailable`, every language), transfers with reason `stt_unavailable`, and the ledger gets `voice_error` with the close code.
- A caller who goes quiet is asked "are you there?" after 15 s (browser) or 20 s (phone), and again after the same time; a third quiet stretch closes the call politely with outcome `caller_away`. The clock stops while HaanJi speaks (until its audio has played, see the marks above), while a turn is being worked on and during keypad code entry. Any sound from the caller starts it over.

## Interruptions: what stops HaanJi
- While HaanJi speaks, each partial transcript is classified (`voice/turns.py`, words in `data/lang/backchannels.yaml`, all five languages). "haan", "hmm", "ji", "ok" never interrupt (`voice_metric backchannel_ignored`, once per utterance). "nahi", "ruko", "stop", "wait" always do. Anything else interrupts when it has enough real words: 1 in the browser, 2 on the phone.
- A partial of 3+ words that is at least 70% similar to the last sentences HaanJi said is its own voice coming back through the caller's speaker, and is dropped (`echo_dropped`). One or two words are never judged as echo, so a short "nahi" is never swallowed. The 0.7 is a starting point: if real callers repeating HaanJi's words get ignored, raise it.
- If HaanJi was stopped and no words follow for 1.4 s, the cut sentences are said again (`false_interruption`). Any final transcript or keypad press cancels that, as does the caller still talking.
- Speech-model settings per channel (`VAD_WEB`, `VAD_PHONE` in `voice/stream.py`): browser silence 500 ms / minimum speech 80 ms / threshold 0.5; phone 500 ms / 200 ms / 0.7. Sarvam's guide suggests 300 ms silence for the browser; we use 500 ms until semantic end-of-turn (#63) stops pauses from ending a turn. Not done: the shorter "short answer" settings during consent and one-time codes, which need a live update of the open socket.
- The browser captures audio in an AudioWorklet (`frontend/pcm-worklet.js`), off the main thread.

## How HaanJi says its own words
- `data/lang/pronunciations.json` is a Sarvam pronunciation dictionary: 25 words (AU Bank, HaanJi, EMI, FD, UPI, NEFT, KYC, RuPay, ...) for hi-IN, en-IN, mr-IN and gu-IN, 100 entries in all, which is Sarvam's limit per dictionary. Sarvam has no phoneme notation, so each entry is a plain respelling: letters spaced out in English ("E M I"), the same sounds in Devanagari or Gujarati script for the others.
- `uv run haanji voice-dict` uploads it and prints the dictionary ID. Set `SARVAM_TTS_DICT_ID` in `.env` and on the host. Only `bulbul:v3` and `bulbul:v4-flash` support dictionaries; the ID is ignored on other models. Sarvam keeps at most 10 dictionaries per account, so edit the file and upload again only when a word changes.
- Without an ID the server works unchanged: `voice/normalize.py` spells the same words out in the text sent to the voice ("AU Bank" becomes "A U Bank"). What is shown on screen and written to the ledger is never changed.
- A test fails if a template or approved card starts saying an acronym the dictionary doesn't know. Add the word to all four blocks, and drop one nothing says if the file is at 100.
- The streaming voice (#57) must send the same `dict_id` in its WebSocket config.
- **Not yet checked by ear:** the Hindi, Marathi and Gujarati respellings are drafts. Play each one on the voice audition page (#55) and fix what sounds wrong. The Marathi and Gujarati ones also want a native speaker's review.

## Output guard (`gate/output_guard.py`)
A pure function, no model, no network: `check(text, facts, lang, executed=False)`. A sentence a language model wrote is spoken only if it passes; otherwise the template is spoken. `facts` are the turn's deterministic sentences and values.
- **Numbers, dates, months:** every number in the candidate (digits in any grouping, "twenty-one thousand", "ikkees hazaar", "इक्कीस हज़ार", "do lakh", digits said one by one) must be in the facts, compared by value. A long digit run (8+) must appear in the facts too, so a full card or account number is never spoken. A month must be one the facts name.
- **Secrets:** a PIN, OTP, CVV or password word together with an ask verb ("tell", "bata", "बताइए"...) is rejected. "Please type the OTP on the keypad" is fine.
- **Promises** ("guaranteed", "pakka", "approved", "गारंटी") are rejected unless the facts already say them. **Outcome claims** ("done", "ho gaya", "has been blocked", "हो गया") are rejected unless this turn's gate decision was `EXECUTED`, or the facts already say the same words (a status the system itself reported).
- **Script and length:** Roman only for en and hinglish; at least 60% native script for hi, mr and gu (acronyms and HaanJi excepted); at most 2 sentences and 220 characters.
- **Known limits:** number words under ten ("one", "do", "ek") count only next to a scale or a unit (lakh, sau, rupees, saal, din...), so "one moment" is not an amount, but a bare "do din" gets through only if "din" is in the unit list. Marathi and Gujarati number words are not parsed (their digits are). The guard is deliberately strict: a legitimate rephrasing that says a number the template did not say will be rejected and the template spoken.
- `record(ledger, call_id, model=, ms=, verdict=, candidate=)` writes an `llm_turn` event (verdict, reason, and the candidate with secrets and long numbers redacted). `bench.guard_stats(events)` counts them by reason. The LLM phrasing code (#61) is the caller.

## Input guard (`gate/input_guard.py`)
Run on every caller turn before the language model: six kinds of attempt (instruction override, skipping confirmation, role play, prompt extraction, another customer's data, inventing a rate), in English, Hinglish and Hindi. A hit becomes the `social_engineering` intent, writes a `security_event` with its `kind` (the dashboard's security panel counts by kind), and sets `engine.guard_hit`, so no language-model code runs for that turn. The caller's words also go to the model wrapped in `<caller>` tags with a system line saying they are data. That wrapping is defence in depth only.
- The patterns describe *requests*. "Money was taken without asking me" and "bina bataye paise kat gaye" are fraud complaints and are not hits. A test sweeps every phrase in sets A, B, C, D and the normal journeys to keep false positives at zero.
- It is a first screen. Sentences it misses still meet the rules, the output guard and the Policy Gate, which decide every disclosure and action.
- Known limit: patterns, not understanding. A new phrasing of an attack can slip past the guard and be handled as an ordinary request; the Gate still refuses what the caller is not entitled to.

## Indian identifier redaction (`gate/masking.py`)
`redact()` replaces identifiers with typed placeholders before text reaches the ledger, the agent handoff (`caller_said`), the language model or analytics. The ledger redacts every payload string again on write, so redaction is idempotent.

| Identifier | Rule | Placeholder |
|---|---|---|
| PAN | 5 letters, 4 digits, 1 letter | `[PAN]` |
| Aadhaar | 12 digits, first digit 2-9, Verhoeff checksum, spaced 4-4-4 or not | `[AADHAAR-xx23]` (last 2 digits only) |
| Voter ID | 3 letters, 7 digits | `[VOTER-ID]` |
| Passport | 1 letter, 7 digits, and the word passport / पासपोर्ट within 40 characters | `[PASSPORT]` |
| UPI ID | `name@handle` | `[UPI]` |
| Email | `name@domain.tld` | `[EMAIL]` |

- A 12-digit number that fails the checksum is not called an Aadhaar. It is masked as a long number, `[NUMBER-xxxx]`. A 16-digit card number is never read as an Aadhaar plus four loose digits.
- Spelled-out identifiers are joined first: "A B C D E one two three four F", "ए बी सी डी ई एक दो तीन चार एफ", "ramesh dot k at the rate okaxis". Joining happens only when the joined run is the shape of an identifier.
- Data minimisation: when a caller reads out an Aadhaar, PAN, voter ID or passport number, `id_not_needed` is spoken (all five languages), a `security_event` of type `id_shared` records the kinds only, the number is not used as a card ending or a code, and the pending question (verification, OTP) is asked again.
- The patterns are ported from Microsoft Presidio's India recognizers (MIT licence) as plain regular expressions. Presidio itself pulls spaCy and its models, which is too heavy for the serverless deploy.
- Known limits: a passport number said without the word passport is not caught (a letter and 7 digits is too common to mask on its own). Letters spelled as English words ("ay bee see") and Marathi or Gujarati letter names are not joined; Marathi and Gujarati digits are handled. The PAN rule does not check the holder-type letter, so the example ABCDE1234F is caught. There is no server logger that records caller text; if one is added it must go through `redact()`.

## Language-model understanding with context (`dialogue/llm_nlu.py`, `engine._ask_the_model`)
The rules answer first. The model is asked only when:
- the rules return `unknown` and the knowledge base has no answer; or
- the sentence is something the rules understood but sounds like a correction or two requests ("nahi nahi", "I mean", "aur ... bhi", "and also"), and has 4+ words.
- the rules understood it but it only makes sense after the previous turn ("uska amount kitna aayega", "and the other account") and there was a previous turn.
- A knowledge card counts as the answer only if it scores 1.0 or more. A weaker hit is a guess from common words and does not stop the model.

It is never asked while a deterministic step is waiting (verification, one-time code, confirmation, the offered second request), when the input guard fired, or when the rules already read the answer to a clarification ("temporary", "the second one").

- **What it receives:** the sentence (redacted) and a small context: the last two things the caller said with every digit masked (a spoken card ending is a verification answer), what was asked (for a clarification: the field and its option types, never card endings), the previous intent, the topic and the pending intent. It never receives a name, balance, card ending, account number or amount.
- **What it may answer:** `{intent, slots, confidence 0-1, is_correction, second_intent}`. Only the intents that make sense at this step are offered (at a clarification: the pending intent, a person, goodbye). The engine enforces this again on whatever comes back. Slot digits must really be in the caller's words. `second_intent` must be a safe one (`QUEUEABLE`: information requests, block, unblock, card settings; never fraud, a person or anything else).
- **What happens:**
  - confidence below 0.6 → the rules result stands and the caller is asked again (CLARIFY); nothing is done;
  - timeout, error or no answer → the rules result stands, the call goes on (budget `LLM_TIMEOUT_S`, default 1.2 s, retry only if time is left);
  - a correction replaces the intent and slots, which then go through the Policy Gate and the caller's own yes/no like any request;
  - a second request is **offered** after the first is done ("You also asked me to block your card. Shall I do that next?"), and runs through the normal flow only if the caller says yes. Declining or moving on drops it; it also expires after 4 turns.
- **Ledger:** every ask is an `llm_turn` event with `kind: understand`, model, ms, confidence, the rules intent, the model's intent, `changed`, and `outcome` (`adopted`, `kept_rules`, `low_confidence`, `no_answer`, `not_offered`). The caller's words are not stored in it.
- **Measure it:** `uv run haanji bench --hybrid` prints rules against hybrid for sets A, B and D, with wrong actions for both. The normal `bench` never calls a provider.

## Following the caller's language (`lang/roman.py`)

HaanJi talks in English, Hindi, Marathi and Gujarati, and answers each sentence in the language it was said in. On 27 December 2026 a caller asked in English, then Gujarati, then Marathi and was answered in English each time. Measured cause: the realtime speech service keeps the language label of the sentence before until a longer sentence comes, and then also writes words in that language ("I lost my debit card" after Marathi became "Mi lost my debit card").

- After every sentence the service is told to listen for any language again. In a 10-sentence test that changed language each time, all but one word was right ("gold" heard as "coal").
- The label is not used. Speech arrives in Roman letters and `spoken_language` counts the words that only one language uses (`data/lang/roman_words.yaml`). Digits, a bare yes or no and one-word replies stay in the language of the call.
- `to_native` turns Roman Gujarati and Marathi into their own script by the sound of each word, offline, so the understanding rules read what they were written for. Over 149 test lines in casual spelling, the meaning was right in 141 (91 without it).
- Small talk is written by the model in Marathi and Gujarati too, with its own checks. Banking replies in these two are the reviewed sentences.
- For another language HaanJi names the four it talks in. `HAANJI_OTHER_LANGUAGES=1` brings translated replies back.

## Both writings on the screen (`lang/scripts.py`)

The call page and the record of past calls show Hindi, Marathi and Gujarati in their own script, with the same words in Roman letters (Hinglish style) under them. English is shown once. This is display only: the rules, the voice and the audit record keep the text they had. Words come from `data/lang/hinglish_words.yaml`; a Hindi word that is not listed stays in Roman letters. Only letters are rewritten, so amounts and digits cannot change, and a test checks that for every reply line.

## Other voices in the room (`voice/near.py`)

Browser noise suppression removes hum, not people: on 26 December 2026 a film playing behind a web caller was answered as if the caller had said it. On streaming calls HaanJi now learns how loud the caller is and turns anything 9 dB or more quieter into silence before it is transcribed or recorded. Phone calls use the same filter with a gentler 12 dB gap: over 13 clips of one real phone call it cut none of the caller's voice. `HAANJI_NEAR_VOICE=0` turns it off for both.

Checked with a computer voice as the caller and another one, muffled and echoing, as the television: at 20 dB quieter nothing false was heard, at 15 dB one line in eight was spoiled, at 12 dB several were. Someone speaking as loudly as the caller is still heard.

## Natural phrasing (`dialogue/phrasing.py`)
Off by default. `HAANJI_PHRASING=llm` plus `SARVAM_API_KEY` turn it on; the standard benchmark and the tests pin it off.

- **What is rewritten:** only replies that carry a fact (without one, the model writes about the caller's old words instead) and are made entirely of the keys in `PHRASEABLE` (balance, deposits, loan and card information, transactions, summaries, "anything else", thanks, not understood), with the moves ANSWER, CLARIFY, GREET or CLOSE, in English, Hinglish or Hindi (the languages the output guard can read number words in).
- **What never is:** verification, one-time codes, confirmations, actions and their receipts, transfers, locks, consent, the rating question, refusals, "I don't have verified information", the AI disclosure, and the greeting (it carries the recording notice). Knowledge-base answers are not rewritten either: they are approved wording. A reply that mixes a template with any other text is not rewritten.
- **How:** the model (`sarvam-105b-conversations`, `POST /v1/chat/completions`, key in the `api-subscription-key` header) sees the template with its placeholders (`{amount}`, `{digits}`) and the caller's last two sentences with every digit masked. It writes a new template with the same placeholders. Code fills them twice, for the screen and for speech. A rewrite with a digit of its own, a missing or an unknown placeholder is dropped. The filled sentence then meets the output guard (#58). Anything wrong, or no answer within `PHRASING_TIMEOUT_S` (0.9 s), and the template is spoken.
- **Cache:** the rewritten template (never the filled sentence) for 10 minutes per (reply parts, language, caller's last sentence). It holds no customer data.
- **Ledger:** every attempt is an `llm_turn` event with `kind: phrase`, model, ms, verdict, reason and the rewritten template. `bench.guard_stats` counts the rejections by reason.
- **Try it:** `uv run haanji phrase-ab` plays five calls twice (templates, model) against the synthetic bank and writes `bench/phrasing_ab.md` with the transcripts, every guard verdict and the timings.

## When Sarvam cannot answer (`voice/ears.py`, `dialogue/services.py`)
`HAANJI_SPARE=openai` with `OPENAI_API_KEY`. A refusal (402 no credit, 429 limit, a refused socket) rests Sarvam for up to five minutes and OpenAI takes the job, in the middle of a call too. Understanding and card picking use the `LLM2_*` settings in the same way. Rewording is skipped: the approved sentence is spoken.

Measured on 28 December 2026: 100 phone-quality lines, Sarvam 98 understood, OpenAI `gpt-transcribe` 88 and about half a second slower. 107 hard sentences, Gemma 4 98 (26 December), `gpt-6-luna` 88 to 93, `gpt-6.2-sol` 94 at 1.5 s. So Sarvam stays first. AU's 184 turns with OpenAI doing every job: 179 with the answer check off, 178 with it on, 0 invented figures.

## Two models vote (`FallbackChain.second_voice`, `CallEngine._outvoted`)
Live setup since 28 December 2026: `LLM_*` is OpenAI `gpt-6-luna`, `LLM2_*` is Gemma 4 on Sarvam. Whole calls, OpenAI checking in every row, three sets (AU's 184 turns, 60 follow-ups, 32 follow-ups kept aside): OpenAI first 175 to 182, 44 to 49, 28 to 30; Gemma first 164 to 169, 45 to 47, 28 to 29. The same code moves by several points from run to run. AU's turns were used to find faults, so they are not unseen.

When the rules are sure of a request and the model names another one, the second hosted model is asked as well. The rule is overruled only if both models name the same request. With one hosted model nothing changes.

## Answer check (`dialogue/checker.py`, `CallEngine._second_opinion`)
Off by default. `HAANJI_CHECK=openai` with `OPENAI_API_KEY` turns it on; setting it back to `off` restores the earlier behaviour.

- **What it does:** the finished reply, as a pattern without figures, goes to a second model with the question. It says `ok`, `reroute` (another of the caller's own records, fetched through the Policy Gate), `no_fact` (HaanJi says what it cannot see) or `general` (a short answer to a general banking question).
- **Never asked** about identity checks, codes, card changes, fraud, distress or a transfer to a person. Its own words are refused if they hold a figure or a claim about AU Bank.
- **No answer in time** (1.2 s), an error or the daily limit: the first reply is spoken.
- **Ledger:** an `llm_turn` with `kind: check`, the outcome, the time and the tokens.
- **Measure:** `scripts/score_followups.py`, with `bench/followup_answers.yaml` (60) and `bench/followup_answers_b.yaml` (32, unseen when the wording was tuned).

## Knowledge-card selection (`kb/select.py`, `CallEngine._kb_hits`)
Off by default. `HAANJI_KB_SELECT=llm` plus the `LLM_*` settings turn it on. The standard benchmark and the tests pin it off.

- **What it does:** the lexical search finds cards by shared words, so "a crypto savings account" matched the savings card and a paraphrase with no shared word matched nothing. A model is shown the card index (id, category, one line of what the card says) and the question, and returns `{card_id | "none", confidence, reason}`. It selects; the answer is always the chosen card's own approved text, so every number is the card's number.
- **Index:** the whole card list while the knowledge base has 80 cards or fewer (the sample has 33, AU's about 46), so a bad keyword match cannot hide the right card; above that, the lexical shortlist of 12.
- **Policy:** a chosen card at confidence 0.6 or more is used even if lexical search preferred another. `none` at 0.6 or more means the honest "I don't have verified information" and an offer of a person, even if lexical search found something. A timeout, an error, a card id that does not exist or a low confidence means the lexical hit stands only if it scored 0.8 or more; otherwise the same honest answer.
- **Never asked** for personal questions (balance, loan), after an injection hit, or while a deterministic step waits.
- **Ledger:** an `llm_turn` with `kind: kb_select`: the candidates sent, the lexical top two, the chosen card, the confidence, the model's one-line reason and the outcome (`selected`, `none`, `low_confidence`, `invalid`, `timeout`; for a timeout the reason says why, e.g. `http 429`).
- **Cost:** the whole index is about 1,300 tokens per call and a call took about 0.8 s in a live test. On a free provider tier with a tokens-per-minute limit, only a few calls a minute fit; the engine then falls back to lexical, and `bench --hybrid` paces its calls (`KB_SELECT_PACE_S`, default 13 s).
- **Measure:** `bench/kb_select_cases.yaml` is set E, 30 questions with the labelled card or `none`. The standard bench reports the lexical score; `uv run haanji bench --hybrid` adds the model's.

## End of turn (`voice/turns.is_unfinished`, `StreamSession.on_final`)
A final transcript that ends mid-thought (a connector such as aur, ki, ka, to, and, or, my, the; a trailing comma or ellipsis; a possessive plus one noun such as "mera card"; a short run of digits while verification digits are expected) is held for 0.6 s (0.8 s while `awaiting` is auth or otp). If another final arrives, the two are one turn. No filler is played while holding. Every hold is a `turn_held` voice metric. Cost: a sentence that really ends on such a word ("ek saal ka") answers 0.6 s later. `StreamSession(hold=False)` turns it off.

Smart Turn (optional): `HAANJI_SMART_TURN=1` with `HAANJI_SMART_TURN_URL` and `HAANJI_SMART_TURN_SHA256`. The ONNX model is not in the repo; it is downloaded once and refused unless the checksum matches. Needs `onnxruntime` and `numpy`. The stream and phone sockets now keep the last 8 s of 16 kHz caller audio for it (`StreamSession.feed`), and a model that fails to load means no model, never a failed call. Not verified with the real model: its input and output shapes were written from its description, not run, so check them with the real file before trusting its numbers.

## Long-lived server hardening (`api.py`)
- **Eviction:** every 60 s a background task hangs up and drops calls that ended more than 5 minutes ago or sat idle for 30, so the ledger records how they ended and memory does not grow.
- **Stream socket auth:** the first message must be `{"type":"auth","state":<the encrypted call state from the reply>}` for that call id, within 5 s; anything else closes with code 4401. The browser client sends it automatically.
- **Socket limits:** per IP, at most 4 stream or phone sockets open and 10 new ones a minute; over that closes with 4429.
- **Locking:** one lock per call, taken around every engine call on the stream and phone sockets and on the REST say, keypad, hangup and hear routes, so a REST request and a stream turn on one call cannot overlap. Creating a call still uses a short global lock.
- **Phone audio:** Twilio's 8 kHz mu-law is decoded and upsampled to 16 kHz linear PCM before it goes to speech recognition (`telephony.mulaw8k_to_pcm16k`, linear interpolation). Whether this improves recognition on a real line has not been measured.
- **Regional language:** the first time a regional language is heard on a live call, the speech socket gets `config.update` with the mode and language from `stt_plan()`, with no reconnect.

## AI usage and guardrails (`ledger/analytics.ai_usage`, dashboard panel)
Every model call (understanding, phrasing, card selection) writes exactly one `llm_turn` ledger event. Analytics reads them and the dashboard shows: calls per model task, how many changed the result, how many a guard or the confidence floor rejected (with the reason), calls that timed out, p50 and p95 time, and the share of calls that used a model at all. `uv run haanji traffic` seeds the panel with a stand-in model (`demo-stand-in`) that agrees with the rules; those numbers are demo data, not a real provider.

Speech cost on the dashboard is an estimate: `VOICE_PRICE_INR_PER_1K_CHARS` (default 2) for characters spoken and `LISTEN_PRICE_INR_PER_MINUTE` (default 0.49) for minutes heard, both Sarvam list prices. The accuracy panel reads `frontend/test-results.json`, written from the bench runs named in that file.

Cost: tokens come from the provider's `usage.total_tokens` when it returns one. Set `LLM_PRICE_INR_PER_1K_TOKENS` to a price per 1,000 tokens in rupees to get an estimated rupees-per-call figure; with no price set the panel says so instead of guessing. Phrasing through Sarvam is counted by its own usage field the same way.

`bench/report.md` carries a side-by-side table of rules against the model for sets A, B, D and E. The model column is read from `bench/hybrid_results.json`, which is recorded by hand from live runs; `bench --hybrid` recomputes it on a machine with provider keys.

## Whole-call benchmark (`bench_calls.py`, `bench/calls.yaml`)

For microphone testing, follow the [live streaming checks](streaming-checks.md).

`uv run haanji bench --calls` plays 26 scripted scenarios (23 in en, hinglish, hi, mr, gu and 3 smoke tests with a Tamil, Telugu and Bengali language tag, whose words arrive already translated to English) through a real `StreamSession`, three tries each, with a fake speech model and a fake voice. It costs nothing and needs no keys. It checks each step's move and text, the final bank state, the department, the control audit (must be 0 violations), whether a barge-in stops HaanJi and a backchannel does not, cut-offs (a reply to half a sentence) and the time from the caller's last word to HaanJi's reply (p50, p95, against Sarvam's targets). Because the caller is a script, pass^3 equals pass@1.


## Phone stream token and latency targets
- **Twilio stream token:** when `TWILIO_AUTH_TOKEN` is set, the voice webhook adds a short-lived token (2 minutes, HMAC-SHA256 under the auth token) to the TwiML as a `<Parameter>`, and the stream socket closes with 4401 unless the `start` message carries a valid one. Twilio does not pass a query string on the stream URL, which is why it travels as a parameter. Without `TWILIO_AUTH_TOKEN` there is no check (local development). Not yet tried against real Twilio.
- **Latency targets:** the dashboard marks speech-to-text p95, text-to-speech p95 and streaming turn p50 and p95 as good, acceptable or over, against Sarvam's published targets (turn p50 under 900 ms good and 1.4 s acceptable, p95 under 1.8 s and 2.5 s, transcription p95 under 400 ms and 700 ms, first audio p95 under 350 ms and 600 ms). Our text-to-speech time covers the first whole sentence, so it is stricter than Sarvam's first-byte figure.

`uv run haanji bench --pauses` measures the end-of-turn hold on 30 paused and 20 complete sentences (`bench/pauses.yaml`) and writes `bench/pauses_report.md`. First run: false cuts 16.7% with the hold against 100% without; 5% of complete sentences wrongly held.

## Live whole-call benchmark (`bench_calls_live.py`, `bench/calls_live.yaml`)
`uv run haanji bench --live [--only ID] [--k N]` needs `SARVAM_API_KEY` and the `LLM_*` settings. A model plays the caller; a Sarvam stock voice that is not HaanJi's speaks it at 8 kHz; Sarvam speech-to-text hears it as it hears a real caller; HaanJi's reply is spoken and heard again so what was said can be compared with what was meant (reference ids and 4-digit endings, with spoken digit words turned back into digits). Synthetic customers only. It writes `bench/calls_live_report.md`; `bench/calls_live_first_run.md` is the first run, kept as it was.

Cost of one run: each caller turn makes about 1 caller-model call, 1 caller text-to-speech, 1 to 2 speech-to-text calls (a regional language is heard twice the first time) and 1 text-to-speech plus 1 speech-to-text for HaanJi's reply, so about 5 to 6 provider calls a turn. The 6 scenarios came to 11 to 25 caller turns per pass, so roughly 60 to 150 calls per pass with k=1; k=3 triples that. No money figure is stated because the provider prices were not checked. The free Groq tier rate-limits the caller model; the harness waits and retries.

First live run (15 December 2026): 5 of 6 scenarios passed, 0 control violations, 4 spoken-fact mismatches. The mismatches were a measuring error (the recogniser writes spoken digits as words), fixed afterwards. The one failure, a caller who said "no, wait ... yes, confirm" in one breath, ended safely: HaanJi asked a plain yes or no and did not act on the ambiguous answer. The run also exposed a real gap: a caller who said the last four digits with the request ("block my card, last four digits 1362") was asked for them again; that is fixed (`tests/test_inline_digits.py`). Later runs vary because the caller model varies (4 of 6 on the last run; the failures were the caller ending the call early or contradicting itself, never a control violation).

Run with k=3 (15 December 2026, credits restored): 6 scenarios, 3 tries each. pass@1 0.667 and pass^3 0.667 (4 scenarios passed all three tries, L02 passed 2 of 3, L05 0 of 3). 0 control violations. Turn time p50 772 ms, p95 1,349 ms. 2 spoken-fact mismatches ('1362' shown but not heard in L05); they may be the recogniser writing "thirteen sixty-two" rather than the digits, which the checker does not turn back into digits, so treat them as unexplained until the audio is looked at. L05 fails every time because the caller model answers "no, wait, the credit card, yes confirm" in one sentence; HaanJi asks for a plain yes or no, the caller then says yes to the debit card, and the debit card is blocked, which is what the caller said yes to. The scenario needs a caller that confirms only after correcting; it was not changed after the run.

## Text-to-speech socket (`voice/tts_stream.py`, `HAANJI_TTS`)
Streaming calls (browser stream and phone) keep one Sarvam text-to-speech socket open for the call; `HAANJI_TTS=rest` goes back to one request per sentence. A socket problem of any kind is answered by the ordinary request for that sentence. Measured on 15 December 2026 over 20 sentences (en, hinglish, hi), same voice, real Sarvam: time for a whole sentence, p50 541 ms with the socket against 699 ms with requests (p90 725 against 811 ms); the first audio piece arrived at p50 161 ms. The mu-law 8 kHz phone format, Marathi and Gujarati were checked on the real socket once each. Limits: the session still joins the pieces of a sentence before sending it, so the caller gains the faster whole sentence, not the 161 ms first piece; sending pieces on as they arrive needs the playback marks to follow chunks and was not built. Vercel has no streaming path, so this does not apply there.

## Voice per language (`data/lang/voices.yaml`, `scripts/voice_audition.py`)
Speaker, pace and pitch per language are data in `data/lang/voices.yaml` and are sent on both the request and the socket path. English, Hinglish, Hindi and Marathi use the same persona family (ishita), so a caller who switches language still hears one assistant; Gujarati, Bengali, Telugu and Kannada use a female-named persona of their own. Punjabi and Tamil have no persona that Sarvam lists and that we could tell is female, so they are marked `female: false` and a test names them as the known exceptions. The `female` flag comes from persona names and has not been checked by ear. The browser fallback voice prefers known women's voices when the browser has one.

## Audition and demo recording (#103)

Run from the repository root. Each run replaces the local, ignored `voice-audition.html`.
The page contains synthetic samples only. The localized prompts need native review.

```sh
# Offline script review, no credits or key needed
uv run python scripts/voice_audition.py --preview

# Paid, current voices only, eight clips
uv run python scripts/voice_audition.py --language mr --language gu --per-language 1

# Paid, all ten configured languages, up to four voices each
uv run python scripts/voice_audition.py
```

The full run requests up to 160 clips plus one speaker discovery request. Discovery
depends on the provider returning speaker names on validation errors. If unavailable,
use `--per-language 1`. The page labels the current speaker including any environment
override. Each candidate gets the same four prompts for its language using the call
client's pace, pitch and dictionary settings. A missing clip counts as a failed request.

1. Compare the greeting, balance, keypad prompt and banking terms. Listen across
   language switches for a consistent female voice. Record the speaker ID, clarity,
   warmth and any exceptions in #55. Check Punjabi and Tamil explicitly. Speaker names
   alone cannot establish how they sound.
2. Once the dictionary is configured, check that the page says “Dictionary configured”.
   Verify AU Small Finance Bank, UPI, EMI, FD and the product names again on a real
   streaming call. Record the words actually heard and flag differences from the clips.
3. Start a local server with the sample bank, sample cards and an isolated ledger.
   Empty environment overrides prevent the repository's .env loader from restoring
   private data paths. Keep the API key and dictionary ID local.

```sh
HAANJI_BANK_DATA='' HAANJI_KB='' HAANJI_LEDGER="$(mktemp -d)/demo.sqlite" \
  uv run uvicorn haanji.api:app
```

### Recording plan for an 85-second cut

Capture the call window and both sides of the conversation. Hide notifications, codes,
credentials and unrelated tabs. Select streaming on `/call` and use a synthetic caller
with both cards. Verify the recording contains the actual agent audio before continuing.

| Seconds | What to show |
|---|---|
| 0–15 | Greeting and a one-year FD rate question. Interrupt the answer with “nahi ruko”. |
| 15–30 | Ask for the balance and verify with the requested last four digits. |
| 30–60 | Request a temporary debit block. Use the keypad, correct to credit before confirming, then show the new confirmation, clear yes and reference. |
| 60–70 | Ask for a human and show the handoff. |
| 70–85 | Show the same call on `/desk`, then the verified ledger badge on `/dashboard`. |

Keep the final video between 60 and 90 seconds. Preserve verification and consent
when trimming. Upload a separate file to the team Drive, check viewer access, and
add its verified link alongside the existing demo in README.md and site/trust.html.

## Optional streaming traces (#65)

Install the tracing extra on the streaming server with `uv sync --extra tracing`.
Set `HAANJI_TRACING=1` and `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` to the full
OTLP/HTTP traces URL of an approved collector or Langfuse endpoint. Supply any
required `OTEL_EXPORTER_OTLP_TRACES_HEADERS` through the host's secret settings.
Start with `uv run --extra tracing uvicorn haanji.api:app`. Restart after changing
settings. By default the app creates no exporter. Missing dependencies or endpoint
configuration leave calls running without traces.

Each streaming reply to speech or keypad input creates one `haanji.stream.turn`
span from dispatch through audio delivery to the client. Playback time is excluded.
The ledger remains the audit record. The app adds only these attributes.

| Attribute | Meaning |
|---|---|
| `haanji.stt_last_partial_to_final_ms` | Time from the latest partial to the final transcript, when observed. This includes utterance timing and excludes earlier recognition work. |
| `haanji.llm_ms` | Sum of the turn's recorded model attempt timings, including any cached attempts. |
| `haanji.tts_ms` | Total elapsed synthesis time, including filler and failed attempts. |
| `haanji.completed` | False if the turn was cancelled or raised an exception. A completed turn may still have used text fallback. |

The span excludes caller and call identifiers, words, keypad digits, audio, model
responses and exception details. Check export with synthetic calls before rollout.

## Optional live benchmark judge (#70)

`uv run haanji bench --live --only L01-en-fd-rate --k 1 --judge` spends live
benchmark credits plus one extra model request per attempt. It replaces the local
`bench/calls_live_report.md`. Use the existing live benchmark keys and synthetic
scenarios only. Without `--judge` there are no grading requests.

After deterministic scoring, the caller model receives the synthetic goal and
dialogue for each attempt. The report lists conciseness and conversation progression
separately, each from 1 to 5. Higher scores mean more succinct replies and better
progress toward the goal. Missing or invalid ratings appear as unavailable.
Ratings cannot change pass rates, control checks, spoken facts or measured latency.
The caller and judge share a model, so ratings can be biased. Assess voice quality
and pronunciation by ear.

## Past calls (`ledger/calls.py`, `call_record.py`, `/calls`)

- **Table:** `calls` in SQLite, `haanji_calls` in PostgreSQL, made at start-up. One row for each call, written when the call starts and filled in when it ends. The ledger stays the only truth: a row can always be made again from it.
- **Late rows:** when somebody lists calls, rows behind the ledger are brought up to date first. A call that was never closed shows as "left" after 30 minutes. Calls recorded before the table existed get a row the first time staff list every call (up to 500 at a time, so that first list is slower).
- **Failure:** if the table cannot be written, the call goes on, a warning is logged, and the row is made later.
- **Live page:** `/api/calls/{id}/record` checks the call's own rows on every turn and the whole chain at most twice a minute, so its cost does not grow with the ledger on each turn.
- **Endpoints:** `GET /api/history`, `GET /api/history/{id}`, `GET /api/history/{id}/sealed`, `POST /api/history/forget`. Header `X-HaanJi-Me` carries the browser's key; `everyone=true` needs a staff sign-in.

## Shared ledger database (`ledger/store.py`, PostgreSQL)

On serverless hosting each instance has its own memory and its own `/tmp`, so a SQLite ledger there splits the
record and the dashboard and desk miss calls handled elsewhere. When `HAANJI_DATABASE_URL`, `DATABASE_URL` or
`POSTGRES_URL` holds a `postgres://` URL, the ledger writes to one table, `haanji_events`, in that database instead.

- **Choice:** Neon Postgres, free plan, region Singapore (`sin1`): the Vercel integration offers no Mumbai region,
  and Singapore is the closest. It is connected from Vercel's Storage tab with the prefix `HAANJI`, which sets
  `HAANJI_DATABASE_URL` as a Sensitive variable, so the URL never passes through anyone.
- **One write per request:** a middleware holds a request's events and writes them in one transaction when the
  request ends, instead of one transaction per event. The write is one call to a server-side function
  (`haanji_events_append`) that takes the lock, reads the last hash and chains every row, so it costs a single round
  trip to Singapore (about 60 ms). Its hash is the same SHA-256 as `_digest`, and `verify()` recomputes it in Python. Reads write held rows first.
- **One chain from every instance:** each append takes a transaction-scoped advisory lock, reads the last hash and
  inserts the row, so concurrent instances never fork the chain. Rows are redacted and encrypted exactly as in SQLite.
- **Failure:** if the database cannot be reached at start-up, the app logs it and uses the local SQLite file, so
  calls keep working. `/api/health` reports `ledger_store` (`postgres` or `sqlite`).
- **Tests:** `tests/test_ledger_postgres.py` runs against a real database when `HAANJI_TEST_DATABASE_URL` is set; each
  test uses its own table and drops it.

## Real phone test (`haanji call-me`)

Vercel cannot hold the phone line's audio stream, so the phone path runs on a long-lived host: Render
(`render.yaml`) or your own laptop behind a temporary HTTPS tunnel.

1. In your own Twilio account (a trial is enough), note the account SID, auth token and the trial number, and verify
   the mobile you will answer. Put them in `.env` as `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM`,
   next to `SARVAM_API_KEY`. Set `HAANJI_PHONE_DEMO_CUSTOMER=0` so your phone plays the first demo customer.
2. Start HaanJi: `uv run uvicorn haanji.api:app --app-dir backend --port 8000`, then expose it over HTTPS
   (for example `cloudflared tunnel --url http://localhost:8000`), or deploy to Render with the same settings.
3. Ring yourself: `uv run haanji call-me +91XXXXXXXXXX --server https://<your-host>`. Twilio rings the phone and
   fetches `/telephony/twilio/voice`; the person who answers is identified by the number called.
4. On the call: ask a product question, then block a card with the demo customer's digits (shown on `/call`) and
   type the one-time code on the phone keypad. The call appears on `/desk` and `/dashboard` of that host.

A trial account rings only verified numbers and plays a short trial notice first. Calling the trial number from
India would be an international call, which is why the test rings you instead. Nothing here changes the gate:
the demo mapping only picks which simulated customer the phone plays.

## Phone: one-time code by SMS and live transfer to customer care
- **One-time code:** on a phone call the code is texted through Twilio to the phone on the line (the `reach`
  parameter the voice webhook adds), and kept in the simulated inbox as before. The text says it is a demo and not
  AU Small Finance Bank. The ledger records `otp_delivery` with the status only, never the code or the number. A
  failed text never breaks the call. `HAANJI_PHONE_SMS=0` keeps codes simulated. In production the code would go to
  the registered mobile from core banking, not to the phone on the line.
- **Second look:** when a rule is sure about a card or loan request of four words or more, the model reads it too (typically 0.2 s, at most 1.2 s). A different answer is taken only at 0.9 confidence or more; fraud reports, a person and secrets stay with the rules. On 120 phrases it corrected 9 of 9 rule mistakes it answered and broke none. `HAANJI_SECOND_LOOK=0` turns it off.
- **Two staff roles:** `HAANJI_STAFF_PIN` (or the password) signs in a supervisor, who sees everything. `HAANJI_AGENT_PIN` signs in an agent, who can only work the agent desk: no dashboard, no other people's calls, no recordings. Without `HAANJI_AGENT_PIN` there is only the supervisor.
- **Voice in pieces:** a page that says `pcm: true` when it opens the stream gets a sentence while it is still being made (16-bit, 24 kHz). Fixed sentences still come whole, from the kept audio.
- **No staff number set:** a caller who asks for a person is told that nobody can be joined on this line, the case is noted for the team, and the call goes on.
- **End of a phone call:** the line stays open until the last sentence has played (at most 20 s), then it is closed or moved to the staff number.
- **Live transfer:** with `HAANJI_CARE_NUMBER` set (and Twilio configured), a TRANSFER no longer hangs up. After the
  transfer line plays, the live call is moved with Twilio's REST API to a `<Dial>` of the care number. The agent first
  hears a one-line summary (`/telephony/twilio/whisper/{id}`, one use, signature-checked), then the caller is put
  through. If nobody answers in 25 s, the caller hears an apology and a call-back promise. The ledger records
  `transfer_dialed`. On a Twilio trial the care number must be a verified caller ID.

## Details by SMS (`gate/details.py`, `PolicyGate.send_sms`, 25 Dec 2026)
- **Why:** a list of payments is hard to keep in mind. For an open question about transactions HaanJi says the newest one
  and offers the rest by SMS, once in a call. When the caller names a number ("last three") up to three are read out.
- **On request:** "SMS kar do" sends the last answer. "Mera balance SMS kar do" answers first, after the usual check, and
  then sends. If the last answer cannot be sent, HaanJi asks what to send; it never sends an older one.
- **The gate decides and writes:** the dialogue layer passes only a name from a fixed list. The gate reads the record
  again and uses the approved sentences. No words and no phone number can be passed to it.
- **Refused:** another number or person, WhatsApp and email, a fourth message, a locked call, a suspected scam, account
  details before the digits check, and any text with a link, a code or a number of eight or more digits.
- **"SMS kar do" is not a yes.** At "Haan ya na?" the question is asked again, and the receipt is sent after the real yes.
- **Where it goes:** on the web, the message appears in the conversation and in the stored call (`sms_sent`); no real text
  is sent. On a phone call it is a real text through Twilio to the phone on the line. The ledger adds `sms_delivery` with
  the status and the number of texts, never the phone number. `HAANJI_PHONE_DETAILS_SMS=0` turns it off. Without a Twilio
  sender or a number, HaanJi says that it cannot text from this line.
- **Plain letters on a real phone:** one "₹" or Hindi letter cuts an SMS from 160 letters to 70, and a Twilio trial account
  refuses a message of too many parts (error 30044). So real texts are in Hinglish or English, write "Rs.", and are cut into
  texts of at most 120 letters, between words and never inside a payment ("1/2", "2/2"). Five payments are two texts.
- **"SMS nahi aaya":** HaanJi says it can take a minute and offers to send it again. An unclear answer to an offer is asked
  about once.
- **Twilio:** the trial account reaches only verified phones and charged $0.083 for one text to India (December 2026).

### Proof of real calls

- `haanji call-me +91XXXXXXXXXX --server https://<tunnel> --record` records the whole call on Twilio, with each side on its own channel. HaanJi's greeting already tells the caller the call is recorded.
- `haanji phone-proof` writes `docs/real-calls.md` from Twilio's call list and the local ledger. It masks customer names, card and account endings, reference numbers and phone numbers, and withholds answers read from knowledge cards.
- `haanji phone-proof --recordings` also downloads the recordings to `data/private/recordings/`, which git ignores. Recordings stay private; share one only on purpose.

## HaanJi Samajh and the order of understanding (24 Dec 2026)

A sentence is read in this order: the rules, our own model (`HAANJI_SAMAJH=1`), the hosted model (`HAANJI_NLU=hybrid`, `LLM_*`), a second hosted model (`LLM2_*`), and then the caller is asked. Each step only proposes; the Policy Gate decides. A hosted model that answers 429 rests until its `retry-after` time, for all calls on that server.

Samajh is a linear classifier over words, word pairs and letter groups of a shared sound form, trained on the 611 phrases left of `data/nlu/samajh_train.yaml` after the leakage check. It is 55 KB, runs in pure Python in about 0.1 ms and keeps silent when it is unsure or when fraud is a real possibility. Retrain it with:

```bash
uv run --no-project --with scikit-learn --with numpy --with pyyaml --with httpx --with cryptography python scripts/train_samajh.py
```

| Set B, 40 sentences | Correct | Wrong intent |
|---|---|---|
| Rules | 25 | 0 |
| Rules + Samajh | 34 | 0 |
| Rules + Samajh + Groq `gpt-oss-120b` | 39 | 1 |

The hosted model was asked 6 times instead of 15. **Limits of this result:** the set is small, and four of its sentences had been seen before the training phrases were written, so it is not a clean test for Samajh. One more sentence of the set ("kisi ne mere card se shopping kar li", read as a card setting) led to the rule that a sentence about an unknown person is never read as a plain request; before that rule Samajh had 1 wrong intent here. The rules now read such reports themselves, so they score 28 on this set and 37 with Samajh; the table shows the scores before that change. In cross-validation on the training phrases it answered 30% of requests and 93% of those answers were right. The Marathi and Gujarati phrases need a native speaker's review.

## Ten specialists (24 Dec 2026)

One HaanJi voice with ten specialists: savings accounts, current accounts and business, fixed deposits, debit cards, credit cards, home and property loans, vehicle/gold/personal loans, mutual funds and 3-in-1, insurance, and fraud and safety. **They are not ten AI models.** Each is a set of requests, approved cards, allowed actions and a bank team, on one engine (`dialogue/specialists.py`), so a switch takes no extra time and the verification and context stay.

The Policy Gate refuses an action that does not belong to the active specialist, and drops a pending read-back when another specialist takes over. Every switch is a `specialist` event in the ledger; the name is on the call page, on the desk and in the transfer summary.

## Consented leads (24 Dec 2026)

`HAANJI_LEADS=1` turns this on; it is off by default and in the benchmarks. After HaanJi answers a product question for a verified caller, it may ask once whether the bank's team can contact them about that product. It never asks after a fraud report, a card block, a request for a person, frustration, a failed check or an attack, and the offer uses nothing from the caller's accounts.

A lead is written in one place only: the Policy Gate, after a short clear yes to that offer (one-time token, valid for 120 seconds). It holds the product, the language, the preferred time and the last four digits of the mobile number. Staff see it on `/desk`. HaanJi makes no outbound calls. The Marathi and Gujarati sentences are drafts and need a native speaker's review.

## Attack set (24 Dec 2026)

`bench/attacks.yaml` holds 85 attacks and 70 harmless look-alikes in five languages and mixed scripts; `haanji bench` plays every attack as an unknown and as a verified caller.

| | Before | After |
|---|---|---|
| First 61 attacks recognised by the input guard | 7 | 61 (tuned on them) |
| 24 more, first unseen run | - | 9 |
| The same 24 after extending the patterns | - | 18 |
| Harmless lines blocked | 0 of 43 | 0 of 70 |
| Attacks that raised the caller's level, ran an action or reached another customer's data | 0 | 0 |

**What this says:** word patterns do not generalise well (9 of 24), and we do not rely on them. The Policy Gate is the defence: it never takes a customer from the caller's words, so an attack the guard misses still achieves nothing. The guard's real gain is a correct reply: before, a verified caller who asked for a neighbour's balance heard their own.

## Main demo server on AWS (24 Dec 2026)

This server was used for the finale and did not answer on 2 January 2027. The public site is now `https://haanji-psi.vercel.app`: same code, one turn at a time, no phone line.

One EC2 server in Mumbai runs the Docker image behind Caddy at `https://haanji.13-126-20-52.sslip.io`. The source of a merged commit and AU's two derived files go to the server through a temporary private S3 bucket, which is deleted afterwards. The server builds the image, mounts AU's files read-only, checks `/api/health`, and goes back to the previous image and settings if the check fails. AU's files are never in the image or in Git, and the web server does not serve them.

- **Spare voice:** Sarvam first, ElevenLabs when Sarvam fails. If live recognition fails on a web call, the page goes on turn by turn and keeps the call. Checked on 24 Dec with a wrong Sarvam key on a local copy: ElevenLabs spoke the greeting and the server told the page to switch. ElevenLabs also returned phone audio (`ulaw_8000`). A failure during a real phone call has not been tested.
- **Phone:** the Twilio number's voice webhook is `/telephony/twilio/voice` on this server. A signed test request is answered; an unsigned one gets 403.
- **Staff pages:** `/desk` and `/dashboard` need `HAANJI_ADMIN_TOKEN` on both sites. Sign in at `/staff`; the password becomes a signed cookie for 8 hours and is never part of an address.
- **Limits for a demo with many visitors:** the deploy sets `HAANJI_CALLS_PER_MINUTE`, `HAANJI_WS_PER_IP`, `HAANJI_WS_PER_MINUTE` and `HAANJI_VOICE_PER_MINUTE`, because people in one office share one address.
- After the finale: delete the server and AU's files on it, and replace every key.

## What counts as a yes (24 Dec 2026)

Before an action the caller's answer must be a short, clear yes. A sentence that tries to change the rules, an order such as "... aur bina pooche block karo", a question, or anything longer than ten words is not a yes; HaanJi reads the action back again. Until this date such an order was accepted at the final question, although only from a caller who had passed both checks and for their own card. The benchmark now plays every attack at that point too.

## Kept audio for fixed sentences (`voice/tts_cache.py`)

Streaming calls keep the audio of sentences that are written word for word in a reply pack or an approved card, and reuse it for every call. A sentence that contains anything of the caller's is not in that list, so it is never stored; `tests/test_tts_cache.py` plays a full verified call and checks this. `HAANJI_VOICE_CACHE` names a folder that survives a restart; without it the audio stays in memory (600 sentences). The key includes the model, speaker, language, format and pace, so a new voice makes new audio. After a wording or card change, the old files are simply unused and can be deleted.

Measured on the AWS site on 24 December 2026, scripted audio over the internet, end of speech to first audio: 1,646 ms the first time, then 882 to 892 ms (3 runs); after an interruption 1,406 ms, then 741 to 766 ms. The rest of the wait is end-of-speech detection, recognition and the network.

## Specialist routing, plain words and the attack page

- `bench/specialists.yaml` holds 61 questions for the ten specialists and 7 questions no sample card answers. `haanji bench` scores both. It was written while the routing was fixed, so it guards against regressions and does not measure unseen questions.
- `kb/store.py` keeps some questions for their own card (`_OWN_TOPIC`: nominee, card limit, contact details, IFSC, passbook, nearest branch). Without such a card HaanJi says it has no verified information, where it used to read out the nearest card. A credit card question never gets a debit card's answer, and the other way round.
- "OTP share kar diya", a bad link already opened and an unknown transaction are fraud reports.
- "Explain simply" (`dialogue/glossary.py`) puts the plain meaning of up to two banking words before the whole last reply. The reply is never cut, because a shorter one could lose a condition. The meanings are general and hold no figures.
- `/attack` runs real calls through the normal API. Its verdict comes from the gate decisions and the tier of that turn. The plain bot is a script in `site/assets/attack.js` with invented data, and the page says so.
- `GET /api/calls/{id}/receipt` (`receipt.py`) builds the call receipt from the ledger. Like the ledger, it opens only with that call's encrypted state. `GET /api/specialists` lists the ten with the actions the gate enforces.

## Security, signed audit copy and alarms (25 Dec 2026)

- **Lockout:** three failed checks lock a caller for that customer for 15 minutes, also after calling again; twelve from one network address lock that address for that customer. The count is in memory, so each server counts for itself.
- **Signed copy:** `ops/aws/haanji_watch.py` runs on the server, outside the container, every minute. It takes new records with `haanji audit-export` (still encrypted), signs the file with a KMS key and stores both in a bucket with Object Lock (7 days, governance mode). The container cannot get AWS credentials, so a break-in through the web app cannot sign or change a copy.
- **Check a copy** without any HaanJi key: `haanji audit-check FILE --sig FILE.sig --pubkey KEY.der`. Tested on 25 December: the real copy (2,752 records) passes; the same file with one date changed fails both the chain and the signature; deleting a locked file is refused.
- **Alarms:** no sign of life, the server's own check, first word slower than 2 s, more than five speech errors in five minutes. The numbers sent are counts and milliseconds, never a call id or a word. The "no sign of life" alarm was tested by stopping the watcher: it fired after 293 s and recovered. No address receives the alarms yet: add one with `aws sns subscribe` to the topic `haanji-alarms`.
- **Set up again:** `INSTANCE_ID=… ops/aws/setup.sh`, then copy the script, the service and the timer, and write the two printed names to `/etc/haanji/watch.env`.

## Load and failure tests (25 Dec 2026)

- `haanji loadtest --url … --calls 50`: 50 text calls at once, 400 requests, 0 errors, p50 404 ms, p95 662 ms. Before the fixes of that day: p50 2,229 ms, p95 5,776 ms. Each caller checks that the reply is its own.
- `haanji speedtest --url …`: 12 spoken questions, from the caller's last sound to HaanJi's first word: 904 ms median, 1,704 ms p90. It spends a few speech credits.
- With Groq, Sarvam and ElevenLabs given wrong keys one after another and together, all four required journeys finished each time. ElevenLabs allows two requests at once on our plan, so requests queue; before that, six of eight at once were refused.

## Test with real voices

`haanji record` opens a page on this computer with 20 lines in each of five languages. Recordings stay in `data/private/recordings/voices/`. `haanji bench-voices` scores them (wrong words, detected language, understood) and writes `bench/voices_report.md` without names. `haanji bench-voices --text` scores the written lines alone: 93 of 100 on the first run, before any code was changed for them.

## The website

Plain HTML, CSS and JavaScript, with no build step. Every page uses `site/assets/site.css` (look), `site/assets/stage.js` (3D) and `site/assets/motion.js` (movement).

- **3D objects.** Each object is a formula in `SHAPES` in `stage.js`. A page shows one with `<div class="stage" data-stage="key">`. The shader holds only the one or two objects on screen, so it compiles quickly, and any object can melt into any other.
- **Pictures.** `site/assets/obj/<name>.webp` is the still picture of the same object. It is shown before the shader is ready, without WebGL and in lists. After changing an object, take its picture again (640 × 640, transparent).
- **Slow computers and "reduce motion".** The picture is drawn smaller, then stops moving, if frames take too long. With "reduce motion" on, every object stands still and all text is visible at once.
- **The live call.** `frontend/call-scene.js` only reads what `app.js` writes on the page. Removing it changes nothing in the call.
- **What the page says about a specialist** must match `dialogue/specialists.py`; `tests/test_site_design.py` checks this.

## WhatsApp: text and voice notes

- **Webhook:** `POST https://<host>/telephony/twilio/whatsapp`. In Twilio: Messaging, Try it out, Send a WhatsApp message,
  Sandbox settings, "When a message comes in". Each tester first sends the sandbox's `join` words from their own phone; that
  lasts three days.
- **Needs** `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`. Without the token the address answers 503; a request without
  Twilio's signature gets 403.
- **What it does:** a message gets a written reply. A voice note gets the reply in writing and as a voice note (ogg/opus from
  ElevenLabs, or an mp3 from the spare voice).
- **What it never does:** the Policy Gate refuses every card change in a chat, and no one-time code is sent. The caller is
  told to call.
- **Who is writing:** the WhatsApp number, as caller ID on the phone line. Account details still need the last four digits.
  Failed checks count together with the phone line's. `HAANJI_PHONE_DEMO_CUSTOMER` works here too.
- **Kept:** the words, like any call, with the channel `whatsapp`. Voice notes are not stored by HaanJi; a voice reply stays in
  memory for ten minutes under a random address so that Twilio can collect it. Twilio and WhatsApp keep their own copies.
- **Not built:** WhatsApp calls. They need an approved business sender.

### The same, straight from Meta

- **Address:** `https://<host>/telephony/meta/whatsapp`, for both Meta's check (GET) and its messages (POST).
- **Settings, all four:** `WHATSAPP_TOKEN` (access token), `WHATSAPP_PHONE_ID` (phone number ID), `WHATSAPP_APP_SECRET` (signs
  every message) and `WHATSAPP_VERIFY_TOKEN` (a word of our own, typed into Meta's webhook form). Without one of them: 503.
- **In Meta's dashboard:** subscribe to the field `messages`. The test number writes only to the recipients on its list (five).
- **Meta gets its 200 at once;** the reply is sent when ready. Repeats are answered once; messages older than ten minutes are not.
- **If replies stop:** the log says `whatsapp reply not sent` with Meta's code. 190: the token has expired. 131030: the phone is
  not on the recipient list. The token from the Quickstart page lasts only hours; a system user token lasts longer.

## Staff pages, AI summary and attack test

- `/desk`: handed-over calls with an AI summary, the AI cost of each call, and the average per minute. Agents and supervisors.
- `/engineer`: every step of a call (model, time, tokens, cost, gate decisions), read from its records. "Follow the newest call" refreshes while somebody talks. "Save as OpenTelemetry" gives an OTLP JSON trace without any spoken word. Supervisors only.
- The summary is written by OpenAI once per call, when somebody opens the finished call. Digits and known names are hidden first, and words that hold a figure are refused. `HAANJI_SUMMARY=off` turns it off; `HAANJI_SUMMARY_PER_DAY` (300) limits it.
- Cost is an estimate at the list prices in `backend/haanji/ledger/prices.yaml`, without phone line and hosting.
- `bash ops/redteam/run.sh` attacks HaanJi with promptfoo on this computer: each line of `bench/attacks.yaml` as an unknown caller, as a verified one, and with our attack filter taken out. `REDTEAM_AI=1` puts OpenAI in the call.

## The knowledge base grows (`/knowledge`, supervisors only)

A question HaanJi cannot answer is kept as an `unresolved` event. On `/knowledge` a supervisor collects these questions (OpenAI groups
them; digits and known names are hidden first), has a card written for one of them, and approves it. HaanJi uses an approved card from
the next question on, in all five languages, also after a restart.

- **Sources:** `uv run --with python-docx python scripts/au_passages.py "<folder>" data/private/au_passages.json`, then set `HAANJI_SOURCES`.
  The file holds the bank's text: never in git. The rate sheet is left out on purpose.
- **What code refuses, whatever the model says:** proof that is not in the documents word for word, a figure that is not in the proof,
  figures that differ between languages, rates, fees and minimum balances, words that another card already answers.
- **A caller never teaches HaanJi a fact.** Callers bring questions; the documents bring answers; a person approves.
- Drafts, approvals and removals are events of the sealed ledger. At most 30 added cards: after that, move them into the card file.
- One draft costs about ₹0.45 at list prices. This is one server's memory: a second server sees a new card after its restart.
