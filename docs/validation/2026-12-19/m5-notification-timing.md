# V3 M5 notification timing pilot · FQ-V2-05

Proposed M5 close-to-notification target is 20 seconds. The planning budget is 10 seconds of candle arrival grace, up to 2 seconds to the next poll, 0.5 seconds for the final API response, 3 seconds for context retrieval, scoring and saving the case, and 2 seconds for notification delivery. The total is 17.5 seconds. The 20-second figure assumes required context and the notification channel are available. [Collector defaults](../2026-12-01/deterministic-market-validation.md#configuration) · [Notification timing budget](../../review-required.md#fq-v2-05-notification-latency-budget)

## Measured cTrader history response

On December 19 at 12:47 Seoul, both markets were closed. The probe reused the authenticated read-only Spotware demo connection and the existing candle checks. It alternated EURUSD and XAUUSD across 15 rounds, with 250 milliseconds between requests. Each historical request asked for up to 13 bars from 19:00 to 20:00 UTC on December 18. All 30 responses contained the same 12 completed M5 opens in the requested window for the respective symbol. The measured round trips exclude authentication, request pacing, and candle validation. [Raw timings](m5-history-timing.json) · [Demo sessions](../2026-12-18/fq-03-ctrader-schedule-audit.md)

| Symbol | Requests | Mean | Maximum |
| --- | ---: | ---: | ---: |
| EURUSD | 15 | 328.85 ms | 395.64 ms |
| XAUUSD | 15 | 328.04 ms | 462.82 ms |

## Simulated close behavior

`.venv/bin/python -m unittest -v market.test_data_validation` passed all 20 tests. The M5 fixtures verified that a forming candle cannot supply the expected closed row, the gate waits through 10 seconds, the retry loop polls after 2 seconds, and a later valid candle allows a single analysis after recovery. The 5-second quote age boundary also passed.

The [BTCUSD open-session demo follow-up](btc-demo-candle-close.md) measured first receipt of a completed M5 candle at 0.792 seconds and an M15 candle at 1.777 seconds. Repeat on the intended instruments and verify actual notification delivery once the V3 notification path is available.
