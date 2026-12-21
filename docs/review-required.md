# Issues and human review

## Deploymentdan so‘ng tekshiruv talab qilinadi

FQ-07 groups the intended-account and deployment-host checks. Use the [deployment queue](upcoming-tasks.md#deploymentdan-song-tekshiruv-talab-qilinadi) for acceptance criteria, including the deployed V2 notification and monitoring handoff checks. Complete these checks before enabling the live scanner.

| Task ID | State | Issue | Impact | Next action |
| --- | --- | --- | --- | --- |
| FQ-01 | Starting limits implemented | The cTrader pilot measured quote age, update gaps, and collector UTC offset. The deterministic gate enforces the approved starting limits. [Timing evidence](validation/2026-12-01/ctrader-demo-timing.md#quote-freshness) | Live freshness sign-off requires verification on the intended server. | Check the deployed collector clock and verify the [configured limits](decisions.md) in an open market session. |
| FQ-03 | Intended-account verification pending | The Spotware demo supplied weekly schedules for both symbols. [Calendar audit](validation/2026-12-18/fq-03-ctrader-schedule-audit.md) | The deployed scanner needs verified session coverage and native candle alignment for the intended account. | Confirm that account's calendar and candle delivery with FQ-07. The historical XAUUSD follow-up is tracked below with [BTV-01 and BTV-08](#backtest-engine-review). |
| FQ-05 | cTrader demo restart checked | A demo-based test blocked stale data, recovered when required inputs became valid, and preserved one analysis across a restart. [Demo evidence](completed-tasks.md) | Recovery from a real network interruption on the intended host remains open. | Run the cTrader disconnect and restart scenarios with FQ-07. Confirm that scanning resumes only after input validation passes and that a completed analysis is recorded once. |
| FQ-07 | H4 and D1 delivery verified; deployment items open | The first historical response supplied the expected bar for both symbols at the 16:00 Seoul M15 and H1 boundary, and on December 16 live H4 and D1 closes were delivered and passed quality checks for both symbols from this environment. [Timing evidence](validation/2026-12-01/ctrader-demo-timing.md#candle-delivery) · [H4/D1 delivery](completed-tasks.md) | Confirmed deployment calendar/session coverage and live disconnect recovery remain open. | Verify the gate against the broker schedule and confirm session coverage and disconnect recovery from the intended server. |

Format: `Task ID | Open/resolved | Issue or question | Impact | Reviewer (if known) | Next action or resolution`

## Archived MT5 pilot

MT5 was an earlier read-only pilot. Its clock discrepancy, calendar and rollover follow-ups, setup replays, and reconnect tests are outside the current cTrader MVP scope. [Feed decision](decisions.md) · [Clock evidence](validation/2026-11-25/mt5-quote-check.md#repeat-usdchf-capture) · [Calendar and rollover evidence](validation/2026-12-18/fq-03-calendar-and-rollover.md) · [Restart evidence](validation/2026-11-27/mt5-mvp-live.md#1815-seoul-m15-rollover-check)

## December 16 cTrader retest

FQ-07 was blocked in the execution environment at 12:21 KST. The demo snapshot command `node scripts/ctrader_feed.mjs --demo --bars 3` and the live application-only check failed before authentication. DNS returned a temporary resolution error, and outbound IP sockets returned `Operation not permitted`. The broker returned no response, so token validity and current quotes and candles are unverified. Rerun the demo snapshot from the intended host with DNS and outbound TLS access to port 5036. All 77 automated tests passed using a temporary in-memory SQLite database and a mocked cTrader peer for the transport tests.

The [December 18 audit](validation/2026-12-18/fq-03-ctrader-schedule-audit.md) later authenticated to the Spotware demo account from the development environment and retrieved symbol schedules and history. FQ-07 tracks the separate check from the deployment host on the intended account.

## V2 rules and deterministic validation

The strategy owner has reviewed the items below. Accepted policy is recorded
in the V2 scope. Work on the open decisions and implementation in
[Upcoming](upcoming-tasks.md#v2-feed-work-before-deployment). Use the deployment
queue to verify behavior that depends on the deployed account or workflow.
[V2 decision sequence](../MVP_SCOPE.md#decision-sequence-and-audit-record) · [Validator behavior](validation/2026-12-01/deterministic-market-validation.md)

| ID | Status | Decision and remaining work |
| --- | --- | --- |
| FQ-V2-01 | Decided | Keep human approval and manual order placement. Confirm opens the approval details and orders still require all existing checks. |
| FQ-V2-02 | Demo depth and calendar freshness checked | H1 continuation uses 100 H4 and 100 D1 candles. Replay requests 130 H4 candles for H4 ranges. The optional timezone grid handles daylight-saving transitions. Provisional 15 s H4 and 20 s D1 grace passed controlled checks on captured demo bars. Live close-to-API calibration and dated XAUUSD exceptions remain open. [Demo evidence](validation/2026-12-19/htf-demo-readiness.md) |
| FQ-V2-03 | Decided | An M15 or H1 sideways breakout can alert with missing H4/Daily context. Mark context incomplete and describe any observed higher-timeframe sideways conditions. Existing alignment requirements still apply to directional continuation and H4 ranges. |
| FQ-V2-04 | Decided | Send the trigger alert after the candle closes. The earlier question about an intrabar alert’s quote and clock requirements no longer applies. Existing freshness and clock checks still govern the validated close and manual-entry preflight. |
| FQ-V2-05 | Setup score and local inbox implemented | The approved [setup weights](setup-quality-scoring.md) and strict threshold above 70% open human review. An undecided signal receives the halfway reminder. Reject cancels the sequence, and Wait retains only the final notice at the next close. The [local inbox](validation/2026-12-19/setup-notification-inbox.md) is verified. External delivery remains open. The [two automated scores](setup-quality-scoring.md#v3-score-proposals) are deferred to V3 if autonomous order placement is approved. |
| FQ-V2-06 | Development complete | Review, candidate-based preflight, development replay and the notification inbox share the next-close deadline. Wait blocks entry on the old candidate. At expiry the final notice is published once, including when a candle arrives late. Deployed verification remains with FQ-07. [Verification](validation/2026-12-19/setup-review-lifetime.md) |
| FQ-V2-07 | Development complete | Both the standalone diagnostics and H1 watcher expose validated candle analysis alongside stale quote status. Candidate preflight continues to require a fresh quote and an active review. [Local tests](validation/2026-12-19/fq-v2-07-stale-quote.md). Deployed verification remains with FQ-07. |
| FQ-V2-08 | Demo data and missing-volume replay checked | All captured Spotware demo H4/D1 bars had positive tick activity. A controlled replay withholding volume from the latest real BTCUSD H4/D1 candle verified rejection and exact missing-field evidence. Sideways replay preserves optional-context gaps on the candidate. [Demo evidence](validation/2026-12-19/htf-demo-readiness.md). Live sideways testing remains open. |
| FQ-V2-09 | Risk preview and local handoff checked | Review receives entry-timeframe ATR and a structural stop reference. With broker inputs, it can calculate draft targets and lots, then recalculate on a manual level change. The monitor continues to follow journaled approved levels. The buffer multiplier awaits calibration and approval. Deployed handoff delivery remains open. [Risk preview](validation/2026-12-19/atr-sizing-review.md) · [Monitoring validation](validation/2026-12-19/live-workflow-pilot.md) |

### FQ-V2-05 notification latency budget

Proposed close-to-notification targets are 20 seconds for V3 M5, 25 seconds for M15 and 45 seconds for H1, including H4 ranges with an H1 trigger. Use the configured candle grace budget plus one polling interval, 0.5 seconds for the final candle request, 3 seconds for context retrieval, scoring and saving the case, and 2 seconds for delivery on a working channel. The totals before rounding are 17.5 seconds for M5, 23.5 seconds for M15 and 40.5 seconds for H1. This assumes required context bars are available by the time the scanner needs them. The grace budget is a planning allowance. The collector can keep waiting for required inputs beyond it. Clock each stage on the deployed path before accepting the targets. [Collector defaults](validation/2026-12-01/deterministic-market-validation.md#configuration) · [Demo close measurements](validation/2026-12-01/ctrader-demo-timing.md#candle-delivery) · [V3 M5 pilot](validation/2026-12-19/m5-notification-timing.md)

## Scanner review

V-01–V-12 were accepted for [replay](validation/2026-12-17/scanner.md) on December 17.
Before live integration verify broker H4/D1 coverage, comparable session history,
untouched net results and deployment recovery. Local PostgreSQL concurrency passed on December 18. Origin and formation marking
remain human inputs. The replay does not train a model or automate approval.

## Backtest engine review

December 19 update · [Follow-up evidence](validation/2026-12-19/backtest-followup.md). The December 17 gross report remains exploratory. Its R6 reservation is superseded.

| ID | Status | Question and next action |
|---|---|---|
| BTV-01, BTV-08 | Native alignment checked, broker confirmation deferred by owner | The native trendbars agree with H1 for the observed complete buckets. Spotware can confirm dated changes and shortened closes if historical calendar records become available. Continue using conservative nominal closes for the diagnostic rerun. |
| BTV-02, BTV-06 | Compared AU-09, EU-13 and XAU-001 | The available references cover structure or a different trigger timeframe. If the strategy owner supplies a new case, compare the approved H1 stop and first intervening zone with the same-feed proxy using its verified decision cutoff. |
| BTV-07 | Three cost scenarios run | The owner confirmed that matched execution exports are unavailable. Keep measured results open pending paired quotes, fees and benchmarked fills. |
| BTV-04 | Source and protocol frozen | Confirm test dataset coverage and calendar provenance when the two [reserved windows](validation/2026-12-19/holdout-protocol.md) become available. The synthetic split check passed. |
| BTV-03, BTV-05 | Closed for replay | Local-hour and frozen-state regression tests passed. |
