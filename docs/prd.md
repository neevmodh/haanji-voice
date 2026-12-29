# HaanJi: product requirements

| | |
|---|---|
| **Product** | HaanJi, a multilingual inbound voice agent for banking |
| **Context** | AUreka by AU Small Finance Bank, Track 3 (Use Case 3: Multilingual Inbound Voice Agent) |
| **Team** | Beyond Logic: Neev Modh (lead), Prachi Patel |
| **Status** | Prototype, live at [haanji.13-126-20-52.sslip.io](https://haanji.13-126-20-52.sslip.io). Submission due 20 December 2026, 11:59 PM IST |
| **Updated** | 17 December 2026 |

## 1. Problem

Calling a bank still means menus ("press 1 for..."), repeated verification, long waits and transfers between teams.
It is hardest for callers who speak Hindi, Hinglish or a regional language and mix them freely. Most voice bots only
read out FAQs. The few that can act let a language model call bank systems directly, which a bank cannot trust.

AU's brief asks for more than a voice FAQ: an agent that understands natural speech in several Indian languages, helps
with real service requests, completes permitted actions safely and hands over to the right team with context, while
keeping control, security and a full audit trail.

## 2. Vision

**The bank call that just listens.** A caller speaks the way they talk to a person, in their own language, and the
call ends with one of three outcomes: a clear answer, a completed request, or a transfer to the right team that
already knows the story.

**The AI talks. The Policy Gate decides.** The language layer only understands and phrases. Every disclosure and
every action passes through a deterministic gate written in plain code, which the model cannot bypass.

## 3. Users

| User | Need |
|---|---|
| **Caller** (AU customer) | ask in their own words and language; get an answer or a done task quickly; never be asked for a PIN or one-time code aloud |
| **Contact-centre agent** | receive transferred calls with the reason, the verified identity level and what has already happened |
| **Contact-centre manager** | see unresolved needs, high-friction journeys, language mix and transfer reasons |
| **Risk and compliance** | prove that no data was shown and no action taken without the required checks; tamper-evident records |
| **Hackathon judges** | try all four required journeys live and check the evidence for each requirement |

## 4. Goals and non-goals

**Goals**

1. Natural, low-effort conversations in English, Hindi and Hinglish, extendable to more Indian languages.
2. The four required journeys end to end: informational, personalised, controlled action and human transfer.
3. Zero control violations: no disclosure or action without the right identity level and explicit consent.
4. Fast replies: first audio within about a second on the web path.
5. Measurable, reproducible evidence for every claim.

**Non-goals for this prototype**

- Connecting to AU's real core banking. The bank interface is a simulation, labelled `SIMULATED` everywhere.
- Payments, transfers of money or any action beyond card controls.
- Voice biometrics as an identity factor.
- A live person joining the call's audio; transfer passes context to the agent desk.

## 5. Core journeys

| Journey | Example | Expected outcome |
|---|---|---|
| **Informational** | "senior citizen ke liye 1 saal FD rate kya hai" | an answer from an approved, cited knowledge card; "I don't have verified information" when no card covers it |
| **Personalised** | "mera balance batao" | verify with the last four digits, ask which account when there are several, answer with masked details |
| **Controlled action** | "mera card kho gaya, block karo" | verify, one-time code on the keypad, ask which card and temporary or permanent, read back, act only on a clear "haan", give the system's reference number |
| **Human transfer** | "mujhe kisi insaan se baat karni hai", fraud, repeated confusion | transfer to the right team (Fraud, Cards, Loans, Grievance) with a summary on the agent desk |

Every reply is one of five moves: **Answer, Clarify, Confirm, Act, Transfer**.

## 6. Requirements

### Must (all built)

| Area | Requirement |
|---|---|
| Conversation | free speech with no menus; interruptions; corrections ("nahi, credit card wala"); several turns of context; clarify instead of guessing |
| Languages | English, Hindi in either script, Hinglish, switching mid-call; Indian number speech ("do lakh pachaas hazaar") |
| Knowledge | answers only from approved fact cards with a source; no number that is not on a card |
| Personal data | balance, relationship summary, transactions, FD, loan EMI, credit card dues, debit card status |
| Actions | block a debit or credit card (temporary or permanent), unblock, online, POS and ATM switches |
| Identity | tier 0 anonymous, tier 1 last four digits, tier 2 one-time code on the keypad; three failures lock the call |
| Consent | single-use consent token bound to the exact action; only a clear "yes" spends it |
| Secrets | never ask for or say a PIN, CVV, password or one-time code; warn and do not store if a caller says one |
| Attacks | refuse other people's accounts, impersonation, prompt injection and full-number requests, and log them |
| Escalation | transfer on request, fraud, failure, lockout, frustration or low confidence, with context |
| Audit | a hash-chained, encrypted record of every turn, decision, confirmation, system call and outcome |
| Reporting | dashboard of containment, unresolved needs, friction by journey, transfers and languages; agent desk |
| Honesty | never claim an action succeeded without the system's result; label all data as simulated |

### Should (built, needs a person to finish)

- Marathi and Gujarati reply packs: built, awaiting native-speaker review.
- Sarvam voices per language: built, final voice not yet chosen by ear.
- Streaming voice and a Twilio phone route: running on real calls to Indian mobiles since 17 Dec 2026 (replies began a median 0.62 s after the end of the caller's turn was detected, about 1.4 s after their last sound). Since 25 Dec 2026 it runs on the AWS server; a real transfer to a person worked on 27 and 29 Dec. Trial account.
- Optional language model for unclear turns, card choice and wording, behind input and output guards.

### Could (after the prototype)

- A shared database so the live dashboard and desk see every server instance.
- More knowledge cards from AU's documents, and more reply packs.
- Voice biometrics as an extra identity layer.

## 7. Rules HaanJi never breaks

1. The model never calls bank systems; only the Policy Gate does.
2. No personal data before verification; no action without a one-time code and a clear "yes".
3. No spoken rate, fee or amount that does not come from an approved card or the caller's own data.
4. No full card or account numbers, ever; only the last four digits.
5. One-time codes travel from the keypad to the gate only, never through speech recognition, the model or logs.
6. Every call ends with an answer, a completed request or a transfer.

## 8. Success measures

| Measure | Target | Result (29 Dec 2026) |
|---|---|---|
| Scripted journeys pass | 100% | 36/36 and 15/15 |
| Control violations in the ledger audit | 0 | 0 |
| AU's test cases routed correctly (private run) | 100% | 184/184 |
| Held-out phrasing, rules only | no wrong intents | 29/40 understood (25/40 the first time), 0 wrong |
| AU's 184 turns with the live AI models | above 95% | 175 to 182 in different runs |
| Phone-band audio understood, 8 languages, to 5 dB noise | above 95% | 60/60 |
| Whole calls through the streaming session | 100% | 26/26 |
| Live voice turn | about 1 s | 1.5 s median, 3.6 s p90 |
| Automated tests | all pass | 3,103 pass |

## 9. Architecture in one line

Speech to text (Sarvam Saaras), then understanding (OpenAI, with Gemma 4 and rules behind it), then the five-move engine, which asks
the fact-card knowledge base or the Policy Gate. The gate alone reaches the simulated core banking. Templates with
Indian number speech feed text to speech (ElevenLabs, Sarvam as the spare). Every step is written to the hash-chained, encrypted ledger
that feeds the dashboard and the agent desk. Details: [architecture.md](architecture.md).

## 10. Data

- **In the repository:** synthetic customers and sample knowledge cards, so anyone can run every test.
- **On the live demo:** AU's dummy-data package (100 customers, 152 knowledge cards from AU's documents and rate sheet).
  It stays out of git, although the repository is private; [au-package-manifest.md](au-package-manifest.md) lists file
  names only.

## 11. Risks

| Risk | Mitigation |
|---|---|
| The model misunderstands and acts wrongly | the model only proposes; the gate checks identity, scope and consent; actions need a read-back and a "yes" |
| Invented rates or charges | numbers only from approved cards; the knowledge base and output guard reject unsupported numbers |
| Social engineering | input guard plus tier checks; attempts are refused and logged |
| Serverless instances do not share memory | encrypted call state travels with each turn; production needs a shared database |
| Free-tier provider limits | rules work without any model; real traffic needs paid tiers |
| Regional wording is wrong | packs marked as drafts until native review |

## 12. Timeline to submission

| Date | Milestone |
|---|---|
| 17 Dec | fixes from the live check of AU's brief deployed |
| 18 Dec | demo video recorded; live voice and phone checks |
| 19 Dec | AU package cross-check, voice choice and native review |
| 19–20 Dec | final acceptance run against every requirement; `main` frozen |
| 20 Dec | submission on HackerEarth |

Open work is tracked in GitHub issues #55, #66, #72, #101, #102, #103 and #104 (#130–#134).
