# EUR/USD historical validation — 16 November 2026

The supplied TradingView FX_EURUSD exports were evaluated using the existing V1, V2 and TrendlineAnchorV1 implementations. All indicator parameters remained at their experimental defaults. The results do not establish that V2 is more accurate or profitable.

## Data and evaluation

Each file contains 300 ordered, unique candles with valid finite OHLC values. All 900 candles were complete at evaluation time. Only time and OHLC columns were used. File names identify the TradingView FX_EURUSD symbol. The underlying provider and executable bid/ask prices have not been independently verified. Source paths and SHA-256 hashes are recorded in results.json.

| Timeframe | First candle open, UTC | Last candle open, UTC | Comparable decisions |
|---|---|---|---|
| 1H | 2026-10-28T09:00:00+00:00 | 2026-11-13T21:00:00+00:00 | 201 |
| 4H | 2026-09-06T21:00:00+00:00 | 2026-11-13T18:00:00+00:00 | 201 |
| 1D | 2025-09-17T21:00:00+00:00 | 2026-11-12T22:00:00+00:00 | 246 |

H1/4H evaluation begins at candle 100. Daily evaluation begins at candle 55, when V2 has sufficient history, while its V1 baseline uses the latest 16 candles. Each pair uses the same completed prefix and decision timestamps. V1 requires more than 65 of 100 directional candles on H1/4H and more than 8 of 16 on Daily.

Outcomes measure close-to-close price movement after 12 or 24 subsequent observed candles of the selected timeframe. A directional hit requires movement strictly in the predicted direction. Zero movement counts as a miss. Direction-adjusted movement multiplies bearish returns by −1. Returns exclude spreads, slippage, financing and entry/exit logic. Missing future outcomes at the end of each export are excluded.

## Classification frequency and stability

| Timeframe | Version | Bullish | Bearish | Sideways | Neutral | Label changes |
|---|---|---|---|---|---|---|
| 1H | V1 | 0 | 0 | 201 | 0 | 0 |
| 1H | V2 | 14 | 52 | 16 | 119 | 34 |
| 4H | V1 | 0 | 1 | 200 | 0 | 2 |
| 4H | V2 | 2 | 42 | 55 | 102 | 25 |
| 1D | V1 | 54 | 130 | 62 | 0 | 46 |
| 1D | V2 | 10 | 32 | 19 | 185 | 35 |

Label-change counts compare adjacent evaluated decisions, including sessions separated by market closures. Agreement requires exactly matching labels, so V1 SIDEWAYS and V2 NEUTRAL count as disagreement.

- 1H agreement was 16/201 (8.0%).
- 4H agreement was 56/201 (27.9%).
- 1D agreement was 28/246 (11.4%).

## Forward outcomes for directional classifications

| Timeframe | Version | Horizon, bars | Evaluated directional labels | Direction hit rate | Mean direction-adjusted movement |
|---|---|---|---|---|---|
| 1H | V1 | 12 | 0 | — | — |
| 1H | V1 | 24 | 0 | — | — |
| 1H | V2 | 12 | 64 | 48.4% | -0.009% |
| 1H | V2 | 24 | 59 | 52.5% | -0.089% |
| 4H | V1 | 12 | 1 | 100.0% | 0.087% |
| 4H | V1 | 24 | 1 | 100.0% | 0.110% |
| 4H | V2 | 12 | 36 | 55.6% | -0.045% |
| 4H | V2 | 24 | 36 | 50.0% | -0.082% |
| 1D | V1 | 12 | 176 | 54.0% | 0.126% |
| 1D | V1 | 24 | 168 | 43.5% | -0.109% |
| 1D | V2 | 12 | 41 | 36.6% | -0.281% |
| 1D | V2 | 24 | 32 | 50.0% | -0.508% |

V1 supplies no H1 directional observations and just one on 4H. Those samples cannot establish comparative directional accuracy. V2 supplies more directional labels, with negative mean direction-adjusted movement at both horizons on all three timeframes. Daily V1 has a positive mean at 12 bars and a negative mean at 24 bars. The versions select different directional subsets, so their hit rates are descriptive conditional statistics.

## Anchor replay

Every completed prefix was evaluated with the default 500-bar maximum window, 5/5 local pivots, 10/10 significant pivots and ATR14. These exports provide at most 300 bars. The analyzer checks rising support and falling resistance. Descending support remains outside its current coverage.

| Timeframe | No valid line snapshots | Candidate snapshots | Confirmed snapshots | Unique returned lines | Final state |
|---|---|---|---|---|---|
| 1H | 70 | 148 | 82 | 20 | CANDIDATE |
| 4H | 91 | 15 | 194 | 34 | CONFIRMED |
| 1D | 93 | 97 | 110 | 13 | CANDIDATE |

Snapshot totals include warm-up periods. NO_VALID_TRENDLINE can include insufficient history or a history containing only broken or low-scoring lines. Returned lines are capped at 20 per snapshot, so unique returned counts describe the displayed diagnostics. They are not counts of every possible anchor pair. A confirmed line has already received a qualifying historical reaction. Confirmation alone is not evidence of subsequent predictive value.

Each returned line records anchor times, confirmation times, detectability, reaction counts, violations, raw score features and state transitions. Nine prefix-versus-full-input checks passed at candles 100, 200 and 300 across the three exports. No returned line had a detectability timestamp later than its evaluation time. This verifies those causal cases. Manually labeled anchor pairs and trend-change reference labels remain necessary for selection accuracy and detection-lag measurements.

## Validation limits and next evidence

- The H1 export spans about 16 calendar days and contains only 201 comparable decisions. Regime coverage is limited.
- Forward windows overlap, and repeated labels and lines are dependent observations. The counts are not independent trades. Confidence or profitability claims would require an appropriate evaluation design.
- The last-100-decision summaries in results.json are chronological stability checks. No model or parameter training was performed, and these summaries should not be treated as independently held-out evidence after inspecting the full sample.
- Session gaps were preserved. H1 intervals include 49/50-hour gaps, 4H includes 52/53-hour gaps, and Daily includes 48/71/72/73-hour gaps. Closures and daylight-saving shifts may explain these intervals. Completeness against a provider trading calendar remains unverified.
- Data-provider candle boundaries were preserved. Scheduled closes use the existing fixed timeframe durations. Provider-specific holiday or shortened-session close times remain unverified.
- EMA and ADX are seeded at the start of each supplied export. Additional prehistory can change early classifications.
- This evaluates each timeframe independently. It does not measure the full strategy with Daily/4H conflict rules, body breaks, news restrictions, risk management or manual trade decisions.
- A larger H1 export, separately reserved later data, and manually reviewed anchors would support the next validation round. Threshold changes should be evaluated on separate chronological periods.

## Reproduction and verification

The validation reads the CSVs directly and writes local results. The connected PostgreSQL data was left intact. Django command outputs were independently checked using an in-memory test database populated from the exports. V1/V2 frequencies, changes, agreement and final anchor states matched. All 19 existing unit/regression tests passed.

For new runs, use the input format and command in the [MVP offline replay procedure](../../research/mvp-feed-evaluation.md#offline-replay-procedure) with a permitted local CSV pack. The archived validation results document the earlier TradingView run.

The accompanying results.json contains source hashes, input audits, per-decision indicators, forward returns, aggregate outcomes and anchor transition records.
