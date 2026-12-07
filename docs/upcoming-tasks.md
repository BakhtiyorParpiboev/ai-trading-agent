# Upcoming tasks

**Parent task:** Validate feed quality and freshness (Notion)

**Next:** Verify the [deterministic cTrader gate](validation/2026-12-01/deterministic-market-validation.md) against the intended broker calendar and synchronized deployment host. Extend rollover coverage to H4 and Daily, and verify live reconnect behavior.

| ID | Task | Acceptance check |
| --- | --- | --- |
| FQ-01 | Flag stale quotes | Starting quote-age and future-clock limits are implemented and covered by tests. Verify them on the intended server. [Timing evidence](validation/2026-12-01/ctrader-demo-timing.md#quote-freshness) |
| FQ-02 | Flag duplicate data | Repeated records are flagged and are not counted as additional data. |
| FQ-03 | Detect missing market-session candles | A missing expected completed candle is flagged; a scheduled closure does not produce a false gap. |
| FQ-04 | Flag inconsistent prices | Records that violate the agreed price checks are flagged; valid records pass. |
| FQ-05 | Verify restart recovery | Restart with an interrupted or stale feed; scanning resumes only after required data passes validation. |
| FQ-06 | Block scans when required data is unusable | The scanner skips work that depends on unusable data and reports why it was blocked. |
| FQ-07 | Pilot direct cTrader market data from a server | The snapshot passed for all four timeframes. The timing study verified one M15 and one H1 close for both instruments. Verify H4 and D1 close delivery, session coverage, and recovery after a disconnect before scanner use. [Timing evidence](validation/2026-12-01/ctrader-demo-timing.md#candle-delivery) |
