# Root cause analysis of the 53 findings in 184 routed turns

## Scope and conclusion

The [acceptance review for #132](https://github.com/neevmodh/haanji-voice/issues/132) covered 184 turns from 176 scenarios at `4f888e8`. The verdicts below come from the subsequent AI review. They are separate from the free-text assessments in that export. The retest used [PR #149](https://github.com/neevmodh/haanji-voice/pull/149) at `461e102` with an expanded local knowledge base. [PR #152](https://github.com/neevmodh/haanji-voice/pull/152) documents the individual corrections.

**The scoring rule accepted the route before establishing whether the response fulfilled the request.** At runtime, broad intent and template selection sometimes discarded qualifiers such as time, direction or requested scope. Where the record lacked the requested fact, the assistant could read a related value without explaining the gap. In the test fixture, setup history could even affect which team received a transfer.

The AI review found 131 acceptable turns, 30 failures and 23 uncertain turns. The 23 uncertain turns require human judgement. A necessary clarification can pass a turn without resolving the whole call.

## Findings by primary cause

Each flagged turn is assigned once. Counts are turns, including language variants.

| Primary cause | Failed | Unsure | Total |
|---|---:|---:|---:|
| Record limitations | 16 | 1 | 17 |
| Transaction investigation | 6 | 5 | 11 |
| Product matching and completeness | 4 | 2 | 6 |
| Card action scope | 0 | 8 | 8 |
| Summary and response order | 4 | 5 | 9 |
| Transfer context | 0 | 2 | 2 |
| **Total** | **30** | **23** | **53** |

### Record limitations

A recorded amount or date was treated as enough to answer a different question about availability, linkage, multiple holdings, future obligations or payouts.

**Expected behaviour**

Scope the result to visible records. State missing facts explicitly and route binding quotes to servicing.

Affected turns include 04en, 09en, 09hi, 12en, 12hi, 13en, 13hi, 14en, 17en, 17hi, 23en, 23hi, 24en, 24hi, 31en, 31hi, H2.

### Transaction investigation

The search could use the wrong direction, assume a payment channel, or treat a ledger entry as evidence of settlement or a specific purchase.

**Expected behaviour**

Preserve transaction clues, request missing details and distinguish posting from receipt. Trace individual attempts separately.

Affected turns include 33en, 33hi, 52en, 52hi, 54hi, 55hi, 59en, 59hi, 63hi, F.1, F-hi.1.

### Product matching and completeness

A general product card could win despite a requested term, or answer only part of a multi-part request.

**Expected behaviour**

Use tenure and product together. Explain suitability limits and flag missing document requirements.

Affected turns include 19hi, 73en, 73hi, 74hi, 78en, 78hi.

### Card action scope

The selected tool could represent a broader operation than the caller requested. The first verification step concealed unresolved target, scope or intent.

**Expected behaviour**

Reject an unknown target, clarify an inquiry and decline unsupported combinations before requesting a one-time password (OTP).

Affected turns include 38en, 38hi, 45en, 45hi, 46en, 46hi, 49en, 49hi.

### Summary and response order

A fixed summary could omit a ranking or status, include irrelevant debts, or ignore the caller’s revised priority.

**Expected behaviour**

Limit output to requested holdings, state missing status, compute the highest visible balance and lead with the requested date.

Affected turns include 66en, 66hi, 67en, 68en, 68hi, 69en, 69hi, D.1, D-hi.1.

### Transfer context

The test setup used a card inquiry to establish identity. Its intent remained in history and biased a later generic handoff.

**Expected behaviour**

Clear the setup intent before the scenario. Verify the destination separately from whether a transfer occurred.

Affected turns include G.1, G-hi.1.

## Why the initial review missed problems

- In 04en the recorded balance was grounded, but the reply did not explain the discrepancy. The original human Pass and subsequent AI Fail are both retained for adjudication.
- In G.1 and G-hi.1 the original assessment credited a successful handoff. It did not establish whether the destination was justified. The review later marked both uncertain.
- In the eight card-action findings a verification prompt did not establish the requested operation was safe to propose. No account changes occurred in the replay.
- The [routing scorer](https://github.com/neevmodh/haanji-voice/blob/461e102/backend/haanji/bench_au.py#L34-L58) accepts a matching tool or knowledge route. Its no-action check accepts a verification prompt. Synthetic counterexamples reproduced both gaps.

## What changed and what remains

The saved retest contains the same 184 inputs. All 53 flagged replies changed and met targeted automated checks. Three previously acceptable replies also changed. The two deposit replies added maturity context, and one summary narrowed its output. The other 128 replies were unchanged. No new human verdicts are implied.

## Follow-up on the three wording failures

At `461e102`, the dialogue engine recognised some literal qualifiers but missed equivalent phrases. This left two requests eligible for an OTP challenge and one balance reply without a caveat. Neither card probe executed a change. The follow-up to merged [PR #149](https://github.com/neevmodh/haanji-voice/pull/149) at `64c9208` checks the original wording for these distinctions.

| Synthetic probe | Before | After |
|---|---|---|
| Geographic restriction expressed as “only within India” | Queued a general online switch | Explains the unsupported scope and offers help |
| Reactivation question beginning “Could I” | Queued an unblock request | Explains how to request reactivation and waits for explicit instructions |
| “Spendable balance” discrepancy | Returned the recorded balance alone | Explains that holds and spendable funds need separate verification |

All 12 new wording variants failed before the fix and passed after it. Two further tests repeat the card probes after strong authentication. A positive control confirms that an explicit unblock command still requires verification. All 34 focused tests passed. Neither card probe created an OTP or left an action pending.

Both private configurations passed all 184 routes and all 53 targeted checks with zero skipped turns and no executed actions. Each replay matched its own saved results at `461e102`. The three newly discovered phrases were outside the original set, so the synthetic tests provide the direct evidence of correction.

The full local suite on the follow-up branch passed 1,026 tests, skipped 6 and failed 19. The same 8 product-routing and 11 rate-sheet coverage tests failed on unchanged main at `9a3f6f1` with the supplied private cards. These coverage failures remain open separately from the three wording cases.

The matching rules still depend on language patterns. Keep adding independent paraphrases and reviewing the resulting behaviour. The route score alone cannot establish answer quality.

**Recommended release checks**

1. Dialogue and policy maintainers should require unambiguous scope before starting verification. Test equivalent phrases, negative instructions and follow-ups through final state. Unsupported scope must leave no pending action.
2. Test maintainers should score required facts, missing-data caveats, forbidden claims, handoff destination and state changes separately from route. Add unseen paraphrases before accepting a fix.
3. Prachi and Neev should review the changed turns privately, prioritising action scope and disputed assessments. Confirm when an unavailable answer requires escalation. Keep #132 open until the decision is recorded.

The transcript parser incident in #153 is separate. These text turns bypass speech recognition. No customer inputs, responses or recordings are reproduced here.
