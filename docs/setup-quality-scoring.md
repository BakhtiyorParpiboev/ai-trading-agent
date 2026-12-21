# FQ-V2-05 · Setup quality score

**Status** · Setup weights and point rules are implemented as `setup-quality/1`. The local inbox follows the approved signal lifetime and three-notification sequence. External delivery remains open.

Use a 1–100% setup quality score at the qualifying candle close. Add the points earned in the relevant column. Keep each weight versioned and show the evidence behind every awarded or withheld point. Setup quality describes technical rule adherence. In V2, the reviewer considers the current execution price, spread, estimated slippage, and trade plan when approving manual entry. [MVP decision sequence](../MVP_SCOPE.md#decision-sequence-and-audit-record)

| Criterion | Healthy trend continuation | Sideways range on H1 or M15 | Sideways range on H4 |
| --- | ---: | ---: | ---: |
| Completed directional body crossing and strict close beyond the frozen zone | 20 | 25 | 20 |
| Directional wick at most the trigger body | 10 | 10 | 10 |
| Frozen line or range structure | 30 | 65 | 45 |
| H4 trend and structure agreement | 15 | — | 15 |
| Daily direction and structure | 10 | — | 10 |
| Trigger relative volume | 15 | — | — |
| **Total** | **100** | **100** | **100** |

The trigger gets 30–35 points in every setup because it determines whether the setup qualifies at that close. Continuation assigns 55 points to the pullback structure and higher-timeframe trend combined. For a local sideways setup, the frozen range carries 65 points because its boundaries determine trade direction. For an H4 range, 25 of those points move to the applicable higher-timeframe alignment checks. [Strategy rules](../MVP_SCOPE.md#confirmed-strategy-rules) · [Replay rules V-01–V-08](../MVP_SCOPE.md#approved-scanner-rules-for-replay-december-17-2026)

## Point rules

| Criterion | Point assignment |
| --- | --- |
| Continuation line | 20 for the valid, frozen line from the confirmed pullback origin through a correctly sloped second pivot, with two independent reactions. Add 10 for at least one more confirmed independent reaction within the band before the trigger. |
| Sideways range on H1 or M15 | 20 for valid frozen boundaries and formation length, 25 for the required two independent reactions on each edge, and 10 per edge with a third qualifying reaction before the trigger. |
| Sideways range on H4 | 10 for valid frozen boundaries and formation length, 15 for the required two independent reactions on each edge, and 10 per edge with a third qualifying reaction before the trigger. The trigger is on H1. |
| H4 trend | 15 when the applicable V2 direction and swing sequence agree and the protected swing is intact. For an H4 range, use the frozen trend preceding the formation and check the protected swing at the trigger. |
| Daily context for continuation | 10 when Daily V2 direction and confirmed swing structure support the trade. Award 5 when verified Daily evidence is neutral or sideways without a clear conflict. Award 5 and flag missing structure confirmation when Daily V2 agrees and the swing check is inconclusive. A clear opposing Daily direction fails eligibility. |
| Daily context for an H4 range | 10 for current Daily V2 alignment with the breakout and the preceding H4 trend. |
| Continuation relative volume | 8 for 1.30× through less than 1.50×. Award 15 for 1.50× or higher. Below 1.30× fails. At 2.00× or higher, retain the news and spread review flag. Use the V-03 same-feed, same-local-hour median of 20 earlier trading days. |

## Signal and review

- Require a completed trigger, a valid prior freeze, and all applicable technical rules before publishing a final score. A failed rule shows its reason. Missing required evidence shows what remains pending. A local H1/M15 range can publish its score with H4/Daily context marked incomplete and can show observed conflicts as context.
- Preserve both V-03 replay thresholds. A 1.40× continuation qualifies in the 1.30× replay group and fails in the 1.50× group. Preserve the comparison results alongside the points.
- Keep news, liquidity, spread, quote freshness, TP/SL, RRR, risk and human approval as separate statuses. Their existing rules still govern entry. Apply freshness checks to required candle evidence. Retain trigger body divided by ATR as evidence under V-10.
- Save the criterion evidence, points, trigger close time and rubric version with the candidate. Use evidence available at that close. Track later follow-through separately. Present the score to the reviewer alongside Reject, Wait and Confirm.

## Human approval

Once the applicable technical checks pass, open a human approval case only for a final setup quality score **above 70%**. Compare the score before display rounding. A score of 70% or lower stays outside the human approval queue.

Show the total score and the points earned and available for each criterion. Explain each deduction and identify missing or unverified evidence by rule and timeframe where applicable. Show pending entry checks alongside the score. The reviewer uses that evidence to choose Reject, Wait or Confirm.

| Case | Review routing |
| --- | --- |
| Final score above 70% | Open a human approval case with the score breakdown and evidence. |
| Final score of 70% or lower | Record the score and reasons without opening an approval case. |
| Failed technical rule or missing required technical evidence | Show the failed rule or pending evidence. A final score requires technical qualification. |

## Signal lifetime and notification retry

The signal time is the qualifying trigger candle's close. In a continuous session this is also the next candle's open. The signal is active from that boundary up to the next expected close on its own trigger timeframe, exclusive. Use the verified broker calendar to determine that boundary. For an H4 range with an H1 trigger, use the H1 close.

Send up to three notifications for a signal awaiting a decision. Schedule the first at the qualifying candle's close and publish it once the setup passes the required checks. Schedule the reminder halfway between signal time and expiry. Publish the final notification at or after the next expected close on the trigger timeframe, using the verified broker calendar.

| Trigger timeframe | First notification | Reminder if pending | Final notification and expiry if pending |
| --- | --- | --- | --- |
| M5 (V3) | 10:00 | 10:02:30 | 10:05 |
| M15 | 10:00 | 10:07:30 | 10:15 |
| H1 | 10:00 | 10:30 | 11:00 |

- Reject disqualifies the setup and cancels every unpublished message. Confirm closes the notification sequence. Wait skips any remaining reminder and holds the case until the next candle close. Its final notification still uses the original expiry.
- The final notification tells the reviewer that the pending signal has expired. At that same boundary the case becomes inactive for approval and manual-entry preflight. Apply the cutoff even if the new candle arrives late or does not qualify. Keep the expired signal in the journal. An already opened position follows the existing exit-monitoring rules.
- Use one signal ID for all three notifications and a different send number for each. Deduplicate transport retries by signal ID and send number so retries do not produce extra reminders. Keep the original signal time, evidence, and score.
- Evaluate the newly completed candle under the existing setup and review rules. If it qualifies, open a new signal at its close. Track each instrument and trigger timeframe independently.

The H1 watcher schedules eligible setups in a durable database inbox. If the worker recovers after expiry, it publishes only the final notice and skips overdue active alerts. The review view and candidate-based entry preflight use the saved deadline even while the worker is offline. [Local inbox verification](validation/2026-12-19/setup-notification-inbox.md) · [Wait and entry preflight verification](validation/2026-12-19/setup-review-lifetime.md)

## Verified implementation

The H1 candidate watcher and the development and validation paths of sequential replay save the rubric version, trigger close, points and deductions, criterion evidence, and review-routing result with the original proposal. A qualified score above 70% records a pending review. A lower or unverified score can be journaled without that status. Inspect the saved score and latest human decision with `python manage.py show_setup_review PROPOSAL_UUID`. Existing proposals keep their original evidence. Use the frozen archive for untouched evaluation.

A line reaction must have a completed close away from the band between its anchors or reactions to count as independent. Both anchors are required for a final line score. Local range candidates preserve optional context warnings even when their points are unaffected. Entry authorization continues to depend on the existing entry checks.

## Examples

- **Continuation · 83%.** Opens a human approval case in the 1.30× replay group. The review shows the line at 20/30 because a third independent reaction was unconfirmed and RVOL at 8/15 because 1.40× meets the minimum but falls below 1.50×.
- **H1 sideways · 90%.** Trigger 35, frozen range 20, two reactions per edge 25, and a third reaction at support 10. An opposing or unavailable Daily bias appears in the context.
- **H4 sideways · 90%.** H1 trigger 30, frozen range 10, two reactions per edge 15, third reaction at one edge 10, H4 alignment 15 and Daily alignment 10.

The approved weights yield minimum final scores of 78 for continuation and 80 for either sideways variant. Every fully scored setup therefore clears 70% with this rubric. The exact 70% boundary is covered by synthetic tests.

## V3 score proposals

Revisit these automated scores if V3 adds autonomous order placement. The criteria below are proposals for that workflow.

| Assessment | Proposed inputs | Examples |
| --- | --- | --- |
| Entry-price quality | Executable ask for a long or bid for a short, adverse movement from the qualifying close in ATR and R, spread relative to its comparable median, and estimated slippage against the execution budget. | A long entry that has already moved materially beyond the signal close receives a lower entry-price score. Quote freshness and invalidation still govern entry eligibility. |
| Expected trade quality | Planned net reward to risk using the reviewed entry and levels, room before the first structural obstacle, and estimated execution costs relative to planned risk. | A valid technical setup receives a lower expected-trade score if an opposing zone sits before its target. For a sideways position, weight each target by its planned share of the position. |

If autonomous order placement is approved, define weights, bands and behavior when current quotes, reviewed levels or target-clearance evidence are missing. A statistical win probability would require separately calibrated outcome data.
