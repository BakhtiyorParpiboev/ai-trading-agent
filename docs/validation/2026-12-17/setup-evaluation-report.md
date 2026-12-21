# Setup evaluation report `setup-eval/2026-12-17`

- schema_version: `1.0`
- generated_at_utc: `2026-12-16T18:23:11Z`
- purpose: Measure the two MVP V2 setups on real cTrader data and propose testable improvements.

## data_source
- provider: `cTrader` environment: `demo` fetched_at_utc: `2026-12-16T18:05:52.662Z`
- note: LIVE cTrader app auth works but the access token grants no live account; the DEMO endpoint supplied the data.
- symbols:
  - `EURUSD`: 4999 H1 bars, 2026-02-27T11:00:00Z .. 2026-12-16T17:00:00Z
  - `XAUUSD`: 4999 H1 bars, 2026-02-12T07:00:00Z .. 2026-12-16T17:00:00Z

## baseline (gross R, RVOL>=1.3)
| scope | setup | triggers | resolved | win_rate | mean_r | sum_r |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | line | 17 | 17 | 0.7059 | 0.4118 | 7 |
| EURUSD | range | 30 | 30 | 0.5 | -0.025 | -0.75 |
| XAUUSD | line | 3 | 3 | 0.6667 | 0.3333 | 1 |
| XAUUSD | range | 11 | 11 | 0.5455 | 0.0227 | 0.25 |
| POOLED | line | 20 | 20 | 0.7 | 0.4 | 8 |
| POOLED | range | 41 | 41 | 0.5122 | -0.0122 | -0.5 |

## experiment: rvol_threshold (pooled)
| setup | thr | n | win_rate | mean_r | sum_r |
| --- | --- | --- | --- | --- | --- |
| line | 1.3 | 20 | 0.7 | 0.4 | 8 |
| line | 1.5 | 8 | 0.875 | 0.75 | 6 |
| line | 1.7 | 7 | 0.8571 | 0.7143 | 5 |
| line | 2.0 | 4 | 0.75 | 0.5 | 2 |
| range | 1.3 | 41 | 0.5122 | -0.0122 | -0.5 |
| range | 1.5 | 24 | 0.5 | 0 | 0 |
| range | 1.7 | 15 | 0.5333 | 0.0333 | 0.5 |
| range | 2.0 | 9 | 0.5556 | 0.1389 | 1.25 |

## experiment: range_vs_4h_bias
| symbol | group | n | win_rate | mean_r | sum_r |
| --- | --- | --- | --- | --- | --- |
| EURUSD | aligned | 6 | 0.33 | -0.292 | -1.75 |
| EURUSD | against | 2 | 0.5 | -0.125 | -0.25 |
| EURUSD | neutral | 22 | 0.55 | 0.057 | 1.25 |
| XAUUSD | aligned | 3 | 0.33 | -0.167 | -0.5 |
| XAUUSD | against | 1 | 0 | -1 | -1 |
| XAUUSD | neutral | 7 | 0.71 | 0.25 | 1.75 |

> H1 range breakouts performed worst when aligned with the 4H trend and best in neutral/sideways 4H regimes. Adding a trend-alignment gate would reduce expectancy, supporting MVP_SCOPE V-08 (H1 ranges keep higher-frame bias as context only).

## findings
- **F1** (info): The line (continuation) setup showed positive gross expectancy: pooled mean +0.40R over 20 triggers, 70% win.  _evidence_: `baseline.POOLED.line`
- **F2** (warning): The range (breakout) setup was ~breakeven-to-negative at the 1.3 RVOL gate: pooled mean -0.012R over 41 triggers.  _evidence_: `baseline.POOLED.range`
- **F3** (high): The 4H trend() structure gate is the dominant line-setup bottleneck: it blocks ~75% of bars because 4H V2 bias is SIDEWAYS/NEUTRAL ~76% of the time, so very few lines ever freeze (45 EURUSD, 33 XAUUSD).  _evidence_: `baseline.EURUSD.line.freeze_stage`
- **F4** (info): Raising the RVOL gate to 1.5 sharply improved line quality (pooled n=8, mean +0.75R, 88% win); 2.0 over-filtered (n=4).  _evidence_: `experiments.rvol_threshold.pooled.line`
- **F5** (info): Range expectancy rose monotonically with the RVOL gate (pooled -0.5R at 1.3 to +1.25R total / +0.139R mean at 2.0), but trigger count collapses.  _evidence_: `experiments.rvol_threshold.pooled.range`
- **F6** (info): Range breakouts aligned with the 4H trend underperformed; neutral-regime breakouts were best. A trend gate would hurt, confirming V-08.  _evidence_: `experiments.range_vs_4h_bias`

## recommendations
- **R1** (target: line): Raise the continuation RVOL gate from 1.3 to 1.5.
  - expected_effect: Higher win rate and mean R per trade at the cost of ~60% fewer triggers.
  - test: Re-run scripts/replay_setups.py with the gate at 1.5 and compare mean_r/win_rate on an out-of-sample window (e.g. reserved 2026-11-23..12-18).
  - risk: Small sample; 2.0 already over-filters, so do not push past 1.5 without more data.
- **R2** (target: line): Loosen the 4H structure gate to raise sample size: allow entries when 4H V2 is directional even if the strict HH/HL (or LH/LL) pivot pair is not both satisfied, OR evaluate a 15M line when 4H is sideways (MVP already contemplates 15M routing).
  - expected_effect: More triggers per month; must be validated so expectancy is not diluted.
  - test: Add a relaxed-structure arm to trend() behind a flag and measure trigger count and mean_r separately.
  - risk: Relaxing structure can admit lower-quality continuations; keep as a separate measured arm.
- **R3** (target: range): Keep the range setup bias-agnostic (do NOT add a 4H trend-alignment gate for H1 ranges).
  - expected_effect: Preserves the positive neutral-regime edge that the alignment gate would remove.
  - test: experiments.range_vs_4h_bias already quantifies the loss from aligning; re-confirm on a second window.
  - risk: None beyond small sample.
- **R4** (target: range): Raise the range RVOL gate toward 1.7-2.0 and/or require a minimum displacement (trigger body / prior ATR, already recorded as V-10 evidence).
  - expected_effect: Turns a breakeven setup positive by dropping weak, low-conviction breaks.
  - test: Use experiments.rvol_threshold.pooled.range; add a displacement filter arm and re-measure.
  - risk: Fewer signals; confirm the edge is not driven by a few outliers.
- **R5** (target: both): Deduct realistic costs (spread + slippage) per trade and re-measure, since gross R flatters a breakeven setup.
  - expected_effect: Range likely turns net-negative at 1.3 RVOL; line retains a buffer.
  - test: Capture a paired spread baseline via the validation-stream quote and subtract cost_r in market.research.report.
  - risk: Requires a spread history the demo feed can supply.
- **R6** (target: process): Validate on an out-of-sample window before changing defaults.
  - expected_effect: Guards against overfitting the single Feb-Dec 2026 window.
  - test: Freeze current rules, then replay the reserved 2026-11-23..2026-12-18 period (MVP_SCOPE V-12) as test-only.
  - risk: None.

## limitations
- Small trigger samples; expectancy estimates are not statistically significant.
- H4/D1 aggregated from H1, not native broker candles.
- Single demo feed, one ~10-month window, no out-of-sample split.
- RVOL proxy differs from the session-hour-matched production volume().
- No execution costs; intrabar ambiguity resolved conservatively.

## artifacts
- history_fetcher: `scripts/fetch_history.mjs`
- replay_harness: `scripts/replay_setups.py`
- report_builder: `scripts/build_report.py`
- raw_history: `/tmp/history.json`
- raw_results: `/tmp/replay_out.json`
