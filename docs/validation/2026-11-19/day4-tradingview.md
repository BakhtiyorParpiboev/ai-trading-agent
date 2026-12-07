# Day 4 TradingView replay — 19 November 2026

TradingView MCP returned 600 FX:EURUSD bars per timeframe. The replay retained bars with scheduled closes at or before 19 November 2026 09:00 Seoul time using fixed 1H, 4H and 1D durations. The response included bars past the requested cutoff, so this filter ran locally.

| Timeframe | Closed bars | Comparable decisions | V1 directional | V2 directional |
|---|---:|---:|---:|---:|
| 1H | 591 | 492 | 0 | 135 |
| 4H | 597 | 498 | 1 | 160 |
| 1D | 599 | 545 | 406 | 102 |

The new replay checks the latest completed 4H and daily candles at every 1H close. V1 classified 4H as flat at all 591 entry checks, so none reached setup evaluation. The single bearish 4H classification occurred outside the 1H sample.

Among V2's 4H directional labels with a measurable forward outcome, 93 of 149 (62.4%) moved in the predicted direction after 12 observed bars and 87 of 137 (63.5%) after 24. Forward windows overlap, the sample overlaps the previous replay, and the results exclude execution and costs. Nine anchor causality checks and all 19 existing unit tests passed. V1 and V2 use fixed rules. Supervised training awaits independently labeled examples.

Use the replay to collect examples where 4H stays flat during a visually directional market. Label bias and market condition separately before comparing rules on a later reserved period. The gate currently assumes daily flat permits a directional 4H bias, as proposed in the MVP scope. The replay covers the V1 bias gate. Complete setup, news, and risk evaluation remain pending.

Reproduce from the project root with the sample archive extracted into the current directory.

```sh
python3 scripts/validate_history.py --h1 1h.csv --h4 4h.csv --daily 1D.csv \
  --as-of 2026-11-19T00:00:00Z --output results.json
```
