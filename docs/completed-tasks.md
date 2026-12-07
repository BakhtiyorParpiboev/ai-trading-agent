# Completed tasks

| Date | Task ID | Outcome | Verification and evidence |
| --- | --- | --- | --- |
| 2026-11-25 | FQ-01 | First read-only USD/CHF quote captured from the OANDA MT5 demo on Ubuntu. | Broker demo sample supplied from MT5's Experts log. [Quote and timestamp comparison](validation/2026-11-25/mt5-quote-check.md#demo-sample). Freshness validation remains open. |
| 2026-11-25 | FQ-01 | Captured and verified a one-minute read-only USD/CHF sample with millisecond observation estimates. | [240 broker-demo observations](validation/2026-11-25/mt5-quote-check.md#one-minute-usdchf-capture). |
| 2026-11-25 | FQ-01 | Completed a second one-minute USD/CHF capture. | [Repeat capture](validation/2026-11-25/mt5-quote-check.md#repeat-usdchf-capture) found a systematic disagreement between converted source time and estimated read time. Freshness validation remains open. |
| 2026-11-26 | FQ-03 | Checked 12 MT5 demo candle series and ran V2 market bias on the completed bars. | [Broker snapshot and V2 results](validation/2026-11-26/mt5-candle-pilot.md#broker-demo-results). |
| 2026-11-26 | FQ-08 | Verified recurring live demo snapshots for US500 and BTCUSD and ran V2 bias on eight completed-candle series. | [Quote, spread, candle and V2 report](validation/2026-11-26/mt5-us500-btcusd.md). Full session coverage and restart recovery remain open under FQ-03 and FQ-05. |
| 2026-11-26 | V2-USD-CAD-M5 | Calculated bearish M5 bias for USD/CAD at 14:20 UTC. | [TradingView snapshot and V2 checks](validation/2026-11-26/usdcad-m5-bias.md). |
| 2026-11-27 | FQ-03 | Verified live completed-candle publication for EUR/USD and gold after MT5 history synchronized. Both had neutral H4 bias. | [Live MT5 checks](validation/2026-11-27/mt5-mvp-live.md). Bar delivery delay and full historical session coverage remain open. |
| 2026-11-27 | FQ-05 | Verified stale-input blocking after shutdown and recovery after an MT5 restart. | [18:15 M15 bar and restart evidence](validation/2026-11-27/mt5-mvp-live.md#1815-seoul-m15-rollover-check). Network interruption recovery remains open. |
| 2026-11-27 | FQ-03 | Verified the uninterrupted 18:30 Seoul M15 rollover for EUR/USD and gold. Both bars were published about 4.5 seconds after close. | [Live delivery timing](validation/2026-11-27/mt5-mvp-live.md#1830-seoul-m15-delivery-timing). One observed close. |
| 2026-11-29 | FQ-01 | Implemented parameterized quote-freshness evaluation and verified that a stale quote is flagged and a fresh quote passes. Thresholds are caller-supplied; no pilot limit is hard-coded. | `scripts/quote_freshness.py`; 19 passing tests over real captured demo rows and synthetic edge cases (`python -m unittest scripts.test_quote_freshness`). [Freshness validation note](validation/2026-11-29/fq-01-freshness-validation.md). Agreed pilot limit and the clock-offset diagnostic remain open. |
| 2026-12-01 | FQ-01, FQ-07 | Measured cTrader demo candle delivery, quote ages and update gaps, and the collector's UTC clock offset. | [Direct demo timing study](validation/2026-12-01/ctrader-demo-timing.md). Both symbols passed the observed M15 and H1 rollover checks. Threshold decisions remain open. |
| 2026-12-01 | FQ-01–FQ-06 | Added deterministic validation ahead of read-only cTrader bias diagnostics and a manual-entry quote preflight. | [Implementation and tests](validation/2026-12-01/deterministic-market-validation.md). The PostgreSQL suite and mocked cTrader tests passed. Live deployment verification remains open. |

For each completed task, record its ID and date, what changed, how it was verified, and a link to the evidence. If any part remains unverified, track it separately in [Upcoming tasks](upcoming-tasks.md) or [Issues and human review](review-required.md).

Format: `Date | Task ID | Outcome | Verification and evidence`
