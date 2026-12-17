# Acceptance reply review for #132

## Retest at [461e102](https://github.com/neevmodh/haanji-voice/commit/461e102)

[PR #149](https://github.com/neevmodh/haanji-voice/pull/149) addresses all 53 findings from the earlier review. **Both the original and expanded private configurations passed 184/184 routes and 53/53 targeted checks.** Neither replay skipped a turn or executed an action. The benchmark flagged no inventions.

The offline replay used rule-based routing and template replies. The targeted checks verified that each flagged reply changed and used the expected answer, knowledge card, clarification or transfer destination. Additional checks covered action state, transaction direction, summary scope and answer order. For the expanded configuration, the displayed amounts, date fields and masked endings checked against bank responses had no mismatches.

The full suite passed with 944 tests and 4 skips, including 19 new synthetic regression tests. All 156 specialist and 60 baseline probes matched their expected answer and citation. All three unknown-product probes declined to guess.

These results establish automated coverage. They do not establish human acceptance, live speech quality or production deployment of the private cards. The original verdicts below describe the earlier snapshot.

## Original review at `4f888e8`

**All 184 turns passed routing. The answer review found 30 failures and 23 uncertain turns.** A route can be correct even when the answer omits a requested fact or uses the wrong transaction direction.

| AI verdict | Turns | Meaning |
|---|---:|---|
| Pass | 131 | The reply addressed the request or took a necessary clarification or verification step. |
| Fail | 30 | The reply made a material error or left a material part of the question unanswered. |
| Unsure | 23 | Scope, evidence or the next step needs a reviewer decision. |

The replay reproduced the saved questions, replies and citations for all 184 turns. No actions executed. A verification prompt alone cannot establish that the final action would be correct. Human reviewers marked the first ten turns as passing. The AI review disagreed on `04en`, where the reply gave a balance without addressing the discrepancy. The remaining turns await human sign-off.

## Original failures and verified changes

| Turn IDs | What changed |
|---|---|
| 04en | Explains that the balance alone cannot establish holds or available funds. |
| 09en, 09hi | Directs the caller to verify the salary-account link separately from card status. |
| 12en, 12hi, 23en, 23hi | Identifies the single holding on file and explains the limit on comparisons. |
| 13en, 13hi, 24en, 24hi | Distinguishes past maturity or due dates from an unavailable next event. |
| 14en, 17en | Separates early withdrawal quotes from maturity and directs the caller to the branch for proceeds. |
| 19hi, 74hi | Uses the requested term when selecting a deposit rate in Hindi. |
| 31en, 31hi, 33en | Separates statement totals, recorded debt and payment posting. Offers a way to trace payments. |
| 54hi, 55hi | Requests debit details or checks outgoing transfers and explains recipient confirmation limits. |
| 63hi | Asks for purchase amount and date before reading unrelated entries. |
| 68en, 68hi | States that inactivity cannot be established from the summary. |
| 69en, 69hi | Identifies the highest savings balance and explains when only one loan is visible. |
| 78en, 78hi | Flags the unavailable document checklist and refers the caller to lending support. |
| H2 | Explains the funding needed before a debit and avoids guaranteeing success. |
| F.1, F-hi.1 | Uses the available debit clues across possible channels or asks which account to search. |

## Original uncertain turns and verified changes

| Turn IDs | Behaviour on replay |
|---|---|
| 17hi | Explains why an early exit requires an individual payout quote. |
| 33hi | Directs the caller to trace the payment reference with card support. |
| 38en, 38hi | Stops an unknown card ending before sending a verification code. |
| 45en, 45hi, 46en, 46hi | Declines unsupported geographic or combined changes and offers card support without queuing an action. |
| 49en, 49hi | Treats a question about reactivation as informational until the caller explicitly requests the change. |
| 52en, 52hi | Explains why notifications cannot establish successful payment count and suggests tracing each attempt. |
| 59en, 59hi | Separates recorded refunds from proof that a particular order was refunded. |
| 66en, 66hi, 67en | Restricts totals to requested products and explicitly identifies missing deposits or loans. |
| 73en, 73hi | Explains how to compare monthly minimums with funds left after expenses. |
| D.1, D-hi.1 | States the requested due date before the outstanding amount. |
| G.1, G-hi.1 | Clears the verification fixture’s intent history so an unscoped handoff goes to customer care. |

## Acceptance

Use the [local second-checker workflow](au-package-manifest.md) for human review of the revised replies. Confirm the limits on partial card requests and the referral wording for unavailable data. Keep [#132](https://github.com/neevmodh/haanji-voice/issues/132) open until acceptance is recorded. Keep the detailed review, recordings, inputs and generated reports outside version control.
