# Upcoming tasks

## Backtest engine validation

**2026-12-19** · [Native-bar rerun, reviewer comparisons and cost sensitivity](validation/2026-12-19/backtest-followup.md) · [Frozen test protocol](validation/2026-12-19/holdout-protocol.md)

| ID | Remaining work | Acceptance check |
| --- | --- | --- |
| BTV-01, BTV-08 | Broker confirmation deferred by owner | Native H4/D1 alignment and the conservative development rerun are verified. When available, confirm dated XAUUSD session changes and shortened closes with the feed provider, then rerun with those close times. |
| BTV-06, BTV-02 | Existing reviewer examples compared | A same-feed H1 comparison with approved SL and target-clearance labels awaits a suitable annotated case. [Review evidence](review-required.md#backtest-engine-review) |
| BTV-07 | Sensitivity runs complete, measured costs unavailable | If matched quotes and execution exports become available, verify spread, commission and slippage, then recalculate net outcomes. |
| BTV-04 | Source frozen, await unseen windows | Evaluate December 21–27, 2026 and January 4–17, 2027 UTC independently once coverage is available. Use the frozen protocol and reject reviewed and cross-window cases through exit. |

## Macro-news entry filter

The development [publisher snapshot gate](validation/2026-12-19/live-workflow-pilot.md) now handles version changes, missing times and overlapping releases. Automate publisher ingestion, agree on freshness and the definition of a major Fed Chair speech, and verify full coverage for the [MVP event list](../MVP_SCOPE.md#macro-news-entry-filter) before enabling live use.

## V2 feed work before deployment

| ID | Next action |
| --- | --- |
| FQ-03, FQ-V2-02 | [Demo history depth and calendar freshness are checked](validation/2026-12-19/htf-demo-readiness.md). Measure first availability at actual EURUSD/XAUUSD H4/D1 closes in an open session to calibrate the starting grace values. Dated historical XAUUSD exceptions remain deferred with BTV-01/BTV-08. |
| FQ-V2-05 | [Setup score, review routing, and the local inbox](setup-quality-scoring.md#verified-implementation) are implemented. Verify deductions on reviewer-annotated development cases when those are available. Connect the selected external delivery channel to the [notification sequence](setup-quality-scoring.md#signal-lifetime-and-notification-retry), then test delivery and recovery against the [latency budget](review-required.md#fq-v2-05-notification-latency-budget). |
| FQ-V2-08 | [Spotware demo volume and missing-field evidence are verified](validation/2026-12-19/htf-demo-readiness.md). Optional-context sideways replay is checked locally. Exercise the sideways path when it is wired to live scanning and repeat on the intended deployment account. |
| FQ-V2-09 | Entry-timeframe [ATR, exit suggestions and lot sizing](validation/2026-12-19/atr-sizing-review.md) and local monitoring are implemented. Calibrate the ATR buffer by setup and timeframe on development data. Verify broker contract and cost inputs, then validate deployed monitoring and handoff with FQ-07. |

[Decision and implementation details](review-required.md#v2-rules-and-deterministic-validation)

## V3 M5 pilot

FQ-V2-05 follow-up. Repeat the [BTCUSD open-session M5/M15 candle-close check](validation/2026-12-19/btc-demo-candle-close.md) on the intended instruments. Validate the proposed 20-second M5 end-to-end target once V3 notifications are implemented.

## Conditional V3 work

FQ-V2-05 follow-up. Revisit [automated entry-price quality and expected-trade quality scores](setup-quality-scoring.md#v3-score-proposals) if autonomous order placement is approved for V3.

## Deploymentdan so‘ng tekshiruv talab qilinadi

The project has not been deployed. FQ-07 groups the checks tied to the deployment host and intended cTrader account. Run them after deployment and before enabling the live scanner. The parent task is **Implement one versioned scanner rule** (Notion). [Validator configuration](validation/2026-12-01/deterministic-market-validation.md#configuration) · [Deployment review](review-required.md#deploymentdan-song-tekshiruv-talab-qilinadi)

| ID | Verification | Acceptance check |
| --- | --- | --- |
| FQ-07 | Intended account connectivity | Confirm the deployed collector can authenticate to the intended cTrader account and retrieve EURUSD and XAUUSD data with read-only access. |
| FQ-01, FQ-07, FQ-V2-07 | Server clock and quote freshness | During an open session, confirm UTC synchronization and verify the configured quote-age limits for M5/M15/H1 (5/10/15 s), the manual-entry quote-age limit (3 s), and the tolerance for future quote timestamps and server clock offset (1 s each). Verify that valid candle analysis stays visible through stale-quote recovery while entry remains gated. [Demo evidence](validation/2026-12-01/ctrader-demo-timing.md#quote-freshness) · [Local stale-quote tests](validation/2026-12-19/fq-v2-07-stale-quote.md) |
| FQ-03, FQ-07, FQ-V2-02 | Broker session coverage and candle delivery | Validate EURUSD and XAUUSD against the intended account's broker calendar. Confirm M15, H1, H4 and D1 close delivery, detect missing candles within sessions, and verify that scheduled closures produce no false gaps. Check H4/D1 alignment and lookback coverage. [Spotware demo calendar audit](validation/2026-12-18/fq-03-ctrader-schedule-audit.md) · [H4/D1 demo results](completed-tasks.md) |
| FQ-05, FQ-07 | Disconnect and restart recovery | Exercise a network interruption and collector restart. Scanning stays blocked while required data is unusable, resumes after validation passes, and does not repeat an already recorded analysis. [Recovery runbook](runbooks/feed-recovery.md) · [Prior restart evidence](completed-tasks.md) |
| FQ-V2-05, FQ-V2-06, FQ-V2-09 | Notification timing, review expiry and monitoring handoff | Measure end-to-end notification delay from a completed candle, verify review expiry and final notice at the next close, and exercise notification recovery and the human monitoring handoff in the deployed workflow. [Local next-close verification](validation/2026-12-19/setup-review-lifetime.md) |

The development checks for duplicates, inconsistent prices and scan gating (FQ-02, FQ-04 and FQ-06) are recorded in [Completed](completed-tasks.md).

## Scanner implementation

TS-01 replay is [complete](validation/2026-12-16/scanner.md). V-01–V-12 replay is implemented. Before live integration, complete the deployment checks above and the [held-out evaluation](review-required.md#scanner-review).

The [H1 cTrader candidate watcher and database deduplication](validation/2026-12-19/live-workflow-pilot.md) passed local tests. Exercise the watcher on an open demo session with a verified calendar, then verify deployed reconnect and restart behavior before enabling it.
