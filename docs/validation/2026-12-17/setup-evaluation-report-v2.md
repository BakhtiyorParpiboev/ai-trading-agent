# H1 development replay · v2

The cTrader demo sample ends before 2026-11-01 UTC. November 1–22 is left out for validation. November 23–December 18 is quarantined. No independent test ran.

Each simulated round trip costs 0.05R (0.03 spread, 0.01 commission, 0.01 slippage). These are sensitivity assumptions. Win rate, mean and peak-to-trough drawdown use resolved net outcomes in exit order. A dash means no eligible outcomes.

| Symbol | Setup and comparison | Signals | Resolved | Mean net R | Win rate | Drawdown R | Exclusions |
|---|---|---:|---:|---:|---:|---:|---|
| EURUSD | line v1 | 11 | 10 | 0.15 | 0.6 | 2.2 | censored 1 |
| EURUSD | line London 1.3× | 1 | 0 | — | — | — | below_threshold 5, insufficient_room 1 |
| EURUSD | line London 1.5× | 1 | 0 | — | — | — | below_threshold 5, insufficient_room 1 |
| EURUSD | line New York 1.3× | 1 | 0 | — | — | — | below_threshold 5, insufficient_room 1 |
| EURUSD | line New York 1.5× | 1 | 0 | — | — | — | below_threshold 5, insufficient_room 1 |
| EURUSD | range v1 | 28 | 28 | -0.0679 | 0.5 | 7.25 | — |
| EURUSD | range v2 | 65 | 65 | -0.1808 | 0.4308 | 15.25 | — |
| EURUSD | range London 1.3× | 15 | 15 | -0.1333 | 0.4667 | 3.45 | missing_volume 6, below_threshold 44 |
| EURUSD | range London 1.5× | 11 | 11 | -0.0273 | 0.5455 | 1.4 | missing_volume 6, below_threshold 48 |
| EURUSD | range New York 1.3× | 15 | 15 | -0.1333 | 0.4667 | 3.45 | missing_volume 6, below_threshold 44 |
| EURUSD | range New York 1.5× | 11 | 11 | -0.0273 | 0.5455 | 1.4 | missing_volume 6, below_threshold 48 |
| XAUUSD | line v1 | 3 | 3 | 0.2833 | 0.6667 | 1.05 | — |
| XAUUSD | line London 1.3× | 0 | 0 | — | — | — | — |
| XAUUSD | line London 1.5× | 0 | 0 | — | — | — | — |
| XAUUSD | line New York 1.3× | 0 | 0 | — | — | — | — |
| XAUUSD | line New York 1.5× | 0 | 0 | — | — | — | — |
| XAUUSD | range v1 | 9 | 9 | -0.1889 | 0.4444 | 3.45 | — |
| XAUUSD | range v2 | 38 | 36 | 0.0056 | 0.5556 | 7.5 | ambiguous 1, invalid_stop 1 |
| XAUUSD | range London 1.3× | 1 | 1 | 0.7 | 1 | 0 | missing_volume 2, below_threshold 35 |
| XAUUSD | range London 1.5× | 0 | 0 | — | — | — | missing_volume 2, below_threshold 36 |
| XAUUSD | range New York 1.3× | 1 | 1 | 0.7 | 1 | 0 | missing_volume 2, below_threshold 35 |
| XAUUSD | range New York 1.5× | 0 | 0 | — | — | — | missing_volume 2, below_threshold 36 |

The v1 rows reuse old signals with known timing leakage and apply the same hypothetical fee once. They are diagnostic only. The original full-period counts are in the [December 17 report](setup-evaluation-report.md).

London and New York are alternative local clocks for the same candidates across all hours. The groups overlap. Range v2 has no volume gate. Its threshold rows are experimental subsets. Exclusions count candidates filtered before signal and signals without a resolved result.

See the [verification note](../2026-12-18/backtest.md) for data limitations and simulation rules.
