# FQ-V2-02 · H4 and D1 history retrieval

[80 measurements](htf-history-timing.json) · Spotware demo, December 19, 2026, 01:19–01:20 Seoul (December 18 UTC).

One authenticated read-only connection ran 20 rounds, rotating the first symbol and period each round. The probe used the snapshot logic in scripts/ctrader_feed.mjs with only H4 and D1. Each trendbars request asked for 21 rows over 46 nominal periods ending at request time. All 80 responses yielded 20 validated completed bars after filtering and trimming. Each series returned the same latest open across rounds.

| Series | Requests | Mean ms | Nearest-rank p95 ms | Max ms |
|---|---:|---:|---:|---:|
| EURUSD H4 | 20 | 341.86 | 399.65 | 504.28 |
| XAUUSD H4 | 20 | 350.50 | 440.79 | 463.19 |
| EURUSD D1 | 20 | 354.66 | 418.70 | 575.18 |
| XAUUSD D1 | 20 | 337.26 | 368.25 | 369.43 |

Monotonic request-to-response timing excludes authentication, pacing and subsequent candle validation. Mean H4 was 346.18 ms and mean D1 was 345.96 ms. A four-request round averaged 2.136 seconds including three 250 ms pauses.

These repeated reads sampled one host and market interval. No H4 or D1 close occurred during the probe. Measure first availability at actual session boundaries using the [prior close probe method](../2026-12-01/ctrader-demo-timing.md#candle-delivery) before setting freshness limits.
