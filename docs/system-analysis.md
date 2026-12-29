# System analysis

How HaanJi works as a system on 25 December 2026: the path of a call, what happens when a part fails, how it scales, where data goes, and how it would join a bank's own systems. Design reasons are in [architecture.md](architecture.md), daily running in [ops.md](ops.md).

## One call

```mermaid
flowchart LR
  C([Caller<br>phone or web]) -->|speech| STT[Speech to text]
  STT --> U[Understanding<br>rules, then a model if unclear]
  U -->|proposes| G{{Policy Gate<br>plain code}}
  U --> K[(Approved<br>cards)]
  G -->|allowed only| B[(Core banking<br>simulated)]
  G --> P([A person<br>with a summary])
  K --> R[Reply from<br>templates]
  B --> R
  R --> TTS[Text to speech] -->|speech| C
  G -.every decision.-> L[(Audit record<br>encrypted, chained)]
  L -.signed copy.-> S[(Locked<br>storage)]
```

1. The caller speaks. The speech service returns words and the language.
2. Rules read the request. If they are not sure, a language model may choose from the requests allowed at that moment. If that fails too, HaanJi asks the caller.
3. Product questions are answered from approved cards. One of ten specialists asks its own one or two questions, for example the balance somebody can keep, or the amount and years of a loan.
4. Personal data and actions go through the Policy Gate. It checks who is calling, what this specialist may do, and for an action a code from the caller's phone and a clear "yes" to exactly that action.
5. Every number in a reply comes from a card, the bank's system or a labelled calculation, never from a model.
6. The call ends with an answer, a finished action or a person who has the summary.

## What fails, and what takes over

Tested on 25 December with real services switched off by wrong keys, on a copy of the live setup with AU's demo data. In every row the FD question, the balance after a check, the permanent card block with code and "yes", and the transfer to a person all finished, and the audit chain verified.

| Switched off | What the caller notices |
|---|---|
| Language models | unusual wording gets "I didn't understand, you can ask about…" instead of a guess |
| Main speech service (Sarvam) | the second voice (ElevenLabs) speaks |
| Both | both of the above |
| Both, and ElevenLabs | the browser's own voice speaks, and typing works. On a phone line there is no third voice; that case has not been tried on a real call |

| Other failures | What happens |
|---|---|
| Core banking does not answer or refuses | HaanJi says nothing was changed and offers a person. It never says "done" without a reference number |
| The live stream breaks | the page goes on turn by turn in the same call |
| A new version is faulty | the deploy checks health and returns to the last version |
| The server stops | an alarm after about five silent minutes (tested: 293 s) |

## Speed and load

| Measured on the live server, 25 December | Result |
|---|---|
| Caller's last sound to HaanJi's first word (12 spoken questions) | 0.90 s median, 1.70 s at p90, 2.02 s slowest. Since 28 December, with a second AI check: 1.5 s and 3.6 s (125 live replies) |
| of which noticing that the caller has finished | about 0.8 s |
| 50 text calls at once, 400 requests | 0 errors, no caller got another's reply; p50 0.40 s, p95 0.66 s |
| 10 text calls at once | p50 0.09 s, p95 0.14 s |

The first run of the 50-call test was slow (p95 5.8 s). Each request built new connections to outside services and wrote to disk for every event. Both are fixed. The load test uses text; it does not show how many **spoken** calls the server or our speech plans can carry at once. ElevenLabs allows us two requests at a time, so requests wait in a short queue.

**From one server to a bank's volume**

| Step | Change | Why it is possible |
|---|---|---|
| Today | one server in Mumbai (2 processors), one database file | enough for the demo |
| Pilot | two or more servers behind a load balancer, PostgreSQL for records | the call's state travels encrypted with the call, and two servers with PostgreSQL are built and tested on our own computer ([scale.md](scale.md)) |
| Bank scale | servers added with load, the bank's phone lines, speech contracts with reserved capacity | the limit becomes speech capacity, not HaanJi's own code (about 5 ms a turn) |

Built and tested, not live: a second server that takes over a web call in 8 to 120 ms. Not built yet: phone calls that move between servers.

## Security in short

| Threat | Control |
|---|---|
| Asking for another person's data | the customer comes from the phone number and the check, never from what is said |
| Guessing the check | three failures lock that caller for that customer for 15 minutes, also after calling again |
| A scammer beside the caller | "AnyDesk", "don't tell anyone" or somebody dictating pauses every action except blocking a card |
| Tricking the model | the model cannot act; 85 attack sentences, each tried three ways, 0 did harm |
| Changing the record later | each record holds the hash of the one before; a copy is signed with a key the app cannot use and kept in storage that refuses deletion for 7 days |
| A stolen staff link | staff sign in; no password in an address |

In a test we changed one record in a copy: both the chain and the signature check failed, as they should. An attempt to delete a locked file was refused.

## Where data goes

| Data | Place | Country |
|---|---|---|
| Call state, audit record, signed copy | our AWS server and storage | India (Mumbai) |
| Speech to text, wording, spare voice | Sarvam | India, an Indian company; to be fixed in a contract |
| The caller's sentence with long numbers hidden, and replies with blanks; never account data | OpenAI | outside India |
| The finished reply, to speak it | ElevenLabs | outside India |

For a pilot with real customers the bank must approve the last two or switch them off. HaanJi runs without them: Sarvam's voice, Gemma 4 or rules only, one more question to the caller when unsure, and a speech service or model inside the bank's own AWS account. We tried Amazon Bedrock in our account; access to its models has not been opened for us, so we make no claim about it.

## Joining the bank's systems

HaanJi reaches the bank only through eleven named requests: seven read, three change a card (block, unblock, switch a channel) and one saves a lead. The simulated bank sits behind the same requests.

| Bank system | What the link needs | Safeguard |
|---|---|---|
| Core banking, card system | the reading and card requests as APIs, a reference number for each action, a safe repeat with the same request number | the gate stays the only caller; least rights per request |
| One-time code | the bank's own code service | HaanJi sends the digits on and never stores them |
| Phone lines | SIP or the present call-centre platform | the present menu stays as the way out |
| CRM | the summary and the lead, both with a masked reference | a lead only after a clear yes |
| Knowledge | product sheets as cards, each with an owner and a date | the loader refuses a card whose sentence and value differ |
| Monitoring | records and numbers to the bank's own tools | no caller's words in the numbers |

A sensible order: knowledge only (no customer data), then read-only requests, then the temporary card block, then the rest.

## Weak points we know

- One server and trial speech plans. A pilot needs contracts and a second server.
- Marathi and Gujarati wording waits for a native speaker.
- A transfer passes the summary. On the phone line a person joins the call (tried on 27 and 29 December); on the web call the desk gets the summary only.
- Our test sentences were mostly written by us, with AI help. First scores on new sentences were 22 of 60 for the specialists' own work before it was built, 93 of 100 for the new voice lines, and 9 of 24 for recognising new attacks.
