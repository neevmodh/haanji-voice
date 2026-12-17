# Acceptance reply review for #132

Reviewed on 17 December 2026 against [PR #149](https://github.com/neevmodh/haanji-voice/pull/149) at `4f888e8` using the local review copy of the knowledge base, rule-based routing and template replies. This assessment covers that snapshot. Recheck the results if the code or knowledge base changes.

**All 184 turns passed routing. The answer review found 30 failures and 23 uncertain turns.** A route can be correct even when the answer omits a requested fact or uses the wrong transaction direction.

| AI verdict | Turns | Meaning |
|---|---:|---|
| Pass | 131 | The reply addressed the request or took a necessary clarification or verification step. |
| Fail | 30 | The reply made a material error or left a material part of the question unanswered. |
| Unsure | 23 | Scope, evidence or the next step needs a reviewer decision. |

The replay reproduced the saved questions, replies and citations for all 184 turns. No actions executed. A verification prompt alone cannot establish that the final action would be correct. Human reviewers marked the first ten turns as passing. The AI review disagreed on `04en`, where the reply gave a balance without addressing the discrepancy. The remaining turns await human sign-off.

## Failures

| Turn IDs | What to correct |
|---|---|
| 04en | Explain the balance discrepancy or state what cannot be verified. |
| 09en, 09hi | Verify the card-to-account link before claiming an association. |
| 12en, 12hi, 23en, 23hi | Address all requested holdings and identify anything missing from the records. |
| 13en, 13hi, 24en, 24hi | Distinguish past events from the next scheduled event. |
| 14en, 17en | Address the requested payout and distinguish maturity from early closure. |
| 19hi, 74hi | Match the requested deposit term in Hindi. |
| 31en, 31hi, 33en | Distinguish outstanding debt, the current bill and payment posting. |
| 54hi, 55hi | Search outgoing transactions and explain the limits of settlement evidence. |
| 63hi | Check for a duplicate purchase or ask for details that narrow the search. |
| 68en, 68hi | Address inactivity explicitly instead of listing holdings. |
| 69en, 69hi | Compare eligible accounts and loans or explain why ranking is unavailable. |
| 78en, 78hi | Address documentation requirements alongside pricing. |
| H2 | Explain funding requirements and any information missing from the schedule. |
| F.1, F-hi.1 | Use the transaction clues to ask a focused follow-up. |

## Uncertain turns

| Turn IDs | Decision for the reviewer |
|---|---|
| 17hi | Does the response sufficiently explain the limits of an early payout estimate? |
| 33hi | Should the assistant clarify payment type before selecting an account? |
| 38en, 38hi | How should the flow reject an unmatched card before execution? |
| 45en, 45hi, 46en, 46hi | Can the requested geographic and channel restrictions be guaranteed, or should the assistant hand off? |
| 49en, 49hi | Does the caller want information or a change? |
| 52en, 52hi | Should the assistant reconcile separate attempts and notifications or escalate? |
| 59en, 59hi | What evidence ties a refund to a specific purchase? |
| 66en, 66hi, 67en | Are included holdings and missing loan balances explicit enough? |
| 73en, 73hi | What additional information is needed to narrow the product choice? |
| D.1, D-hi.1 | Should the corrected request change the order of the answer? |
| G.1, G-hi.1 | Is the selected transfer destination justified by the conversation? |

## Retest and acceptance

Use the [local second-checker workflow](au-package-manifest.md) with the same approved private inputs. Reviewers should check the flagged turns against the private replies, record decisions locally and rerun the full set after corrections. Test card scope with synthetic data before approving any action path. Keep [#132](https://github.com/neevmodh/haanji-voice/issues/132) open while findings remain unresolved.

Only coverage and gaps are published here. Keep the detailed review, recordings, inputs and generated reports outside version control.
