# TrendlineAnchorV1 research and implementation

## Inspection

The Django project stores Decimal OHLC candles with instrument, timeframe and opening timestamp. The scope describes proposed pivot/zone selection, with no implemented trendline, pivot, ATR or ZigZag utility. There is no chart or execution implementation. Dependencies are Django and psycopg. MarketBiasV1/V2 are independent Python classes. Their shared OHLC validator can be reused. Tests use unittest.

The isolated module belongs in `market/trendline_anchor.py`, with a disabled-by-default configuration flag. It returns diagnostics and writes no database records. Existing bias classes, models, routes, entry conditions, risk and manual execution rules remain outside its responsibilities.

## Research proposal

Confirmed local pivots use five bars on each side. Significant pivots use ten on each side. Confirmation occurs at the close of the last right-side bar. Record both pivot opening and confirmation closing times. ATR14 normalizes swing prominence, touches, rejection and violations. Candidate pairs use confirmed lows for rising support and confirmed highs for falling resistance. Evaluate multiple pairs, anchor separation, subsequent independent reactions, rejection size, violations, age, distance and geometric consistency.

Two anchors establish CANDIDATE. Subsequent independent reactions establish CONFIRMED. Buffered close violations establish BROKEN. Empty valid results produce NO_VALID_TRENDLINE. Future labeled examples may support a lightweight ranking model such as LightGBM. All current settings and scores are experimental.

## Explicit implementation conventions

- Input is a chronological single-symbol/timeframe series with timezone-aware timestamps. Evaluation time is required. Only bars whose scheduled close has occurred are analyzed. Duplicate, reversed or overlapping bars fail validation. Gaps are reported and never filled. The latest 500 completed bars form the analysis window.
- Geometry uses bar indices in the supplied series. Output includes timestamps and original input indices. Pivot prices use wick extremes. Equal extremes select the earliest occurrence within the pivot window, provided both sides have a strictly lower high or higher low.
- ATR uses the first bar range, seeds with the mean of the first 14 true ranges and then uses Wilder smoothing. Each pivot's prominence is the smaller excursion on its two sides divided by ATR at the pivot. Default minimum prominence is 1 ATR. Zero ATR excludes anchors.
- Local pivots are returned for inspection. Anchor pairs require significant pivots. Confirmation waits for the significant right window. Minimum separation is ten bars. Equal-price anchor pairs are excluded.
- The line must have no buffered close violation between its anchors. After the second anchor, any close violation beyond 0.5 ATR marks the line permanently broken for this evaluation history. Break observations before significant-pivot confirmation are recorded, with their availability distinguished by the candidate's detection time.
- Additional touches count only after the second anchor's confirmation close. They require an extreme within 0.5 ATR and a close rejecting in the correct direction by at least 0.25 ATR. Reactions must be separated by at least five bars and a move away from the tolerance band. The original anchors never count as additional reactions. Breaks take priority over touches.
- Scores sum weighted anchor prominence, separation and capped independent reactions/rejection, then subtract violations, age, current distance and anchor-to-anchor wick penetration. Raw features and weights are returned. Scores are ordering values, with no probability interpretation. Default weights are experimental. Broken lines remain diagnostic results and cannot become the selected valid line.
- Candidate detection time is the later anchor confirmation. Every result includes the evaluation time and configuration. Replaying with a fixed input origin and evaluation time excludes later bars. Rolling windows can drop old lines, so archived diagnostics are needed for long-term identity tracking.

## Scope conflicts and open validation

The strategy illustrates descending support as well as descending resistance. This experiment initially implements rising support and falling resistance as requested. Adding descending support, replacing scanner line selection, or promoting V2 to control entries requires a separate decision. Diagnostic ATR bands and close violations do not redefine the strategy's body-break or wick rules.

V1/V2 comparison covers H1, 4H and Daily. The Daily adapter implements the documented strict 8-of-16 threshold while existing V1/V2 classes remain intact. V2 periods count bars on each timeframe. Historical outcome horizons also count bars, so Daily 12/24 outcomes mean 12/24 completed daily bars.

Historical candle data and manually reviewed anchors are not bundled. Validate across instruments and regimes, record first detection time, inspect missing sessions, compare against manual labels, and evaluate future reactions out of sample before promoting these settings. No prediction advantage is established.

## Synthetic diagnostic example

Generated by the command using the small-window unit-test configuration. This checks mechanics and is not historical market evidence.

```json
{
  "status": "CONFIRMED",
  "line_type": "RISING_SUPPORT",
  "slope_per_bar": 0.5,
  "detected_at": "2026-01-01T08:00:00+00:00",
  "independent_rejections": 1,
  "violations": 0,
  "score": 3.1319511962305935
}
```
