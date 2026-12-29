# Business case

Checked on 25 December 2026. Every outside figure has a source at the end. Nothing here claims a saving we have measured: no real customer has used HaanJi.

## The problem

AU Small Finance Bank already uses voice bots at scale. In October 2026 it reported 19 voice bots, about ₹500 crore of loans disbursed through them in the year so far at about half the cost, and first use in a few customer service cases [1]. In January 2026 it said voice bots handle nearly 25% of inbound calls [2], and in July 2026 that they work in 11 languages [3].

So "a bot that answers calls" is not new to the bank. The open question is the next step: letting the voice agent **act**, for example block a card, without risking a wrong action, a data leak or an answer nobody can explain later. The bank's own plan asks for "deterministic, auditable Agentic AI" and a "model-agnostic, multilingual voice platform" [4].

**HaanJi is the control layer for that step.** The AI talks. The Policy Gate, plain code, decides what may be shown or done, and every decision is in a record that can be checked.

## Who gains what

| Who | Today | With HaanJi |
|---|---|---|
| Caller | waits, repeats the problem, may not get their own language | an answer or a card block in one call, in four languages; a person whenever they ask |
| Care agent | repeats identity checks and simple questions | gets the calls that need a person, with a summary |
| Risk and audit | listens to samples | every action has its check, its "yes" and its result in a signed record |
| Product teams | learn about gaps late | unanswered questions are listed and become new approved cards |

## Cost of one call

| | Cost | Basis |
|---|---|---|
| A person | ₹55 to ₹75 outsourced, ₹85 to ₹130 in-house | a vendor's estimate per connected call, mostly telecalling [5] |
| A commercial voice AI call | about ₹21 | the same vendor, all costs, 1 lakh calls a month, 2.5 minutes [5] |
| A platform price | about ₹7.50 | Sarvam's "as low as ₹3 a minute" for voice agents, 2.5 minutes [6] |
| HaanJi, speech only | ₹1.10 to ₹2.90 | our own scripted calls of 0.6 to 1.5 minutes at list prices: ₹0.49 a minute heard, ₹2 per 1,000 characters spoken [6]. Without phone line, hosting, support and people |
| HaanJi, all AI, measured | ₹5.79 (₹2.24 a minute) | 60 of our own voice calls, 25 to 29 December 2026, list prices, ElevenLabs voice: speaking ₹1.58, listening ₹0.49, language models ₹0.17 a minute. An estimate, not a bill |

## When it pays back

Assume the worst case: every call reaches HaanJi first, and every call it does not finish still costs a full human call. Then it pays back once the share of calls it finishes alone is higher than *AI cost ÷ human cost*.

| AI cost per call | against ₹55 | against ₹85 |
|---|---|---|
| ₹7.50 | **14%** | 9% |
| ₹21 | **38%** | 25% |

Result per 1 lakh calls a month, with a person at ₹55:

| Calls finished without a person | AI at ₹7.50 | AI at ₹21 |
|---|---|---|
| 25% | saves ₹6.3 lakh | **loses ₹7.3 lakh** |
| 40% | saves ₹14.5 lakh | saves ₹1 lakh |
| 60% | saves ₹25.5 lakh | saves ₹12 lakh |

So the price per call and the share finished alone decide everything. We do not know HaanJi's share on real calls. The pilot exists to measure it.

Gains we do not count in money: calls answered at night, fewer repeat calls, a lost card blocked sooner, leads saved only after a clear yes.

## Pilot: 90 days, three journeys

| Days | What | Go on only if |
|---|---|---|
| 1 to 30 | the bank's staff call it; test core banking, test customers | 0 wrong actions, 0 data leaks, answers approved by the product teams |
| 31 to 60 | 5% of real calls: FD questions and balance | at least 25% finished alone, complaints not above the human line |
| 61 to 90 | add temporary card block; 20% of calls | the same, and the cost per finished call is below a human call |

**Stop at once** on one wrong action, one leak of a customer's data, or an audit chain that does not verify. A switch sends every call to people within a minute.

**Measured each week:** calls finished alone, repeat calls within 7 days, transfers and why, wait before the first word, complaints, questions without an approved card.

## Rules that apply

| Rule | What HaanJi does |
|---|---|
| RBI's guidance on responsible AI, 10 December 2026: tell the customer they are talking to an AI (149) [7] | the greeting says so |
| Access to a person when asked or needed, and a choice of channel without AI (151) [7] | "agent se baat karni hai" transfers at any point |
| Agentic AI whose actions can be reconstructed, overridden and stopped (142) [7] | gate decisions, consent and results in one record per call; actions can be switched off |
| Safe behaviour when a model or service is down (162) [7] | tested with the AI model and both speech services off; see the [system analysis](system-analysis.md) |
| From 1 January 2027, zero liability for a third-party fraud reported to a small finance bank within five calendar days [8] | fraud calls block the card first, then go to a person; the record holds the time of the report |

## Risks

| Risk | Answer |
|---|---|
| A cloned voice | the voice is never proof of identity; a code on the registered phone is needed for every action |
| Customers do not trust an AI | it says it is one, and a person is one sentence away |
| Marathi and Gujarati wording sounds unnatural | native speakers review it before the pilot |
| Data outside India | the pilot uses a model hosted in India or none; see the [system analysis](system-analysis.md#where-data-goes) |
| Lock-in to one AI company | speech and model providers are settings; two of each have been run |

## Sources

1. AU Small Finance Bank, results release and presentation for Q2 FY27, 24 October 2026 ([BSE filing](https://www.bseindia.com/xml-data/corpfiling/AttachHis/52b76147-9cd8-4a19-accf-cc297174299b.pdf)).
2. Q3 FY26 earnings call, January 2026: "voice bots handle nearly 25% of inbound calls" ([third-party transcript](https://gloom.sh/stocks/aubank:nse/transcripts/q3-2026)). The separate 25% target in the April 2026 call is about outbound calls.
3. Q1 FY27 earnings call ([transcript from the bank](https://www.au.bank.in/pdfs/quaterly-compliance/2026-27/Call-transcript_Q1FY27.pdf)).
4. AU investor presentation, 24 September 2026, page "Six bets" ([NSE filing](https://nsearchives.nseindia.com/corporate/AUBANK_24092026230354_Revised_Investor_Presentation_SE.pdf)).
5. Caller Digital, "Voice AI India pricing: cost breakdown" ([article](https://www.caller.digital/blog/voice-ai-india-pricing-cost-breakdown)). The company sells voice AI, so read its figures with care.
6. Sarvam AI price list ([page](https://www.sarvam.ai/api-pricing)).
7. RBI, Guidance on Responsible Adoption of Artificial Intelligence in the Financial Sector, 10 December 2026 ([text](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13782&Mode=0)). Numbers in brackets are its paragraphs.
8. RBI, amendment to the Small Finance Banks Responsible Business Conduct Directions, transactions on or after 1 January 2027 ([text](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13544&Mode=0)).
