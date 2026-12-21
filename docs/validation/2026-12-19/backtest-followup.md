# Backtest validation follow-up · December 19, 2026

[Machine-readable results](backtest-followup.json) · [Prior development report](../2026-12-17/setup-evaluation-report-v2.md) · [Independent test protocol](holdout-protocol.md)

## BTV-01 and BTV-08 · Native H4 and D1

Requested Spotware cTrader demo H4 and D1 trendbars for both symbols in bounded UTC windows between February 1 and November 1, 2026. Each query requested up to 1,000 bars. Responses included older bars, so the capture kept only the requested dates, rejected duplicates within each response and checked that pages covered the start of each request. Analysis compared only complete nominal H4/D1 intervals inside the H1 capture. It found the H4 grid at 17:00, 21:00, 01:00, 05:00, 09:00 and 13:00 New York local time, with Daily opening at 17:00 local time. The UTC phase shifts by one hour between winter and summer.

| Symbol | Native H4 matched to H1 | Native D1 matched to H1 | Missing native slots versus estimated session model | Line candidates, earlier to native replay |
| --- | ---: | ---: | ---: | ---: |
| EURUSD | 1,052 | 175 | 0 | 6 → 7 |
| XAUUSD | 1,113 | 185 | 6 H4, 1 D1 | 0 → 3 |

All matched buckets agreed on open, high, low, close and total tick volume. For diagnostic replay, a native bar becomes eligible at its nominal end. This prevents early use on scheduled short days and can delay a signal compared with the actual close. A missing or mismatched required higher-timeframe bar blocks continuation in the corresponding context window. H1 ranges still show their available context. The 17 existing XAUUSD H1 gap events remain in the H1 model. The owner deferred broker confirmation of date-specific closures and exact shortened closes. The development-only native mode is separate from the default scanner.

## BTV-06 and BTV-02 · Existing reviewer examples

The comparison uses the frozen bars available at each original decision cutoff and the 0.05R cost scenario. AU-09 and EU-13 are previously reviewed structure examples. The reviewer did not approve exact stops or intervening levels for them. The proposed prices below are calculated proxies. Prior reviewer feedback flagged tight stop distance across the original case pack.

| Case | Entry reference | Simulated SL | First opposing pivot | Target proxy | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| AU-09, XAUUSD H1 | 1775.708 | 1783.758 | 1771.848 | 1758.4005 | Target beyond opposing pivot |
| EU-13, EURUSD H1 | 1.09329 | 1.09521 | 1.09319 | 1.089162 | Target beyond opposing pivot |
| XAU-001, OANDA M15 | 3618.074 | 3655.384, reviewer example | Unverified | 3559.744, reviewer example | About 1.56R gross. Exact H1 comparison needs a verified cutoff and the same trigger timeframe |

AU-09, EU-13 and XAU-001 come from distinct historical sources. Each is read on its own feed. The review provides useful checks on the target rule and highlights where a strict pivot differs from the user's wider gold-stop rationale. Agreement with an approved H1 SL and obstacle zone remains unmeasured until corresponding labels exist. [Reviewer case notes](../2026-11-20/v2-case-review.md) · [Reviewed gold example](../../../training-data/human-reviewed/healthy-trend/XAU-001/human-review.md)

## BTV-07 · Execution cost sensitivity

Applied 0R, 0.05R and 0.10R per round trip. The reference scenario uses 0.03R spread, 0.01R commission and 0.01R slippage. The stress scenario doubles each component. This is development replay with hypothetical costs. The owner confirmed matched execution exports are currently unavailable.

| H1 range | Signals / resolved | Mean R at 0R | Mean net R at 0.05R | Mean net R at 0.10R |
| --- | ---: | ---: | ---: | ---: |
| EURUSD | 65 / 65 | −0.1308 | −0.1808 | −0.2308 |
| XAUUSD | 38 / 36 | +0.0556 | +0.0056 | −0.0444 |

EURUSD win rate was 43.08% and maximum drawdown at reference cost was 15.25R. XAUUSD win rate was 55.56% and maximum drawdown was 7.5R, with one ambiguous exit and one invalid stop excluded. Under the target-room proxy, none of the ten continuation candidates produced a completed trade in any scenario. Five failed the minimum volume gate across both clocks, and the other five had inadequate target room. The linked JSON gives separate London and New York RVOL results and estimates by scenario.

## BTV-04 · Frozen version and verification

The frozen source and protocol are ready for the two future UTC windows. The reporting command distinguishes windows and rejects reviewed cases, exits beyond a window, and resolved or ambiguous test rows without explicit exit-close evidence. Verified by two synthetic held-out cases and an isolated extract of the source archive with a disposable SQLite database. Existing test suite ran 89 Django tests with one PostgreSQL-only concurrency test skipped. The offline replay suite passed 11 tests. No holdout market data was requested.

```sh
python scripts/backtest_followup.py /tmp/history.json /tmp/btv-native.json
python -m unittest scripts.test_replay_setups
sha256sum --check docs/validation/2026-12-19/holdout-source.sha256
```

The two local market-data inputs are temporary raw captures. Their hashes and the native capture time are recorded in the results JSON. The development report and source archive preserve results and rules without distributing the raw broker data.
