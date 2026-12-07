# Two-pair V2 replay review

This review covers the 30 cases in the original replay PDF. The PDF preserves the original price levels and decisions. After this review, V1 candle counts are comparison diagnostics and V2 supplies the active 4H bias. See the [updated rules](../../../MVP_SCOPE.md).

## Reviewer feedback

| Case | Disposition | Feedback to carry forward |
| --- | --- | --- |
| EU-01 | Passed by reviewer | Keep the reasoning. Keep V1 for comparison and size positions to a maximum planned 1% of current account balance. |
| EU-02 | Drawing review | Overall good. Improve line and anchor placement. Use this feedback when adding the follow-through chart and 4-8 hour macro and fundamental review. |
| EU-03 | Good candidate and healthy-trend reference | The reviewer accepted the visible trend and setup reasoning. V1's flat reading has no bearing on the V2 decision. |
| EU-04 | Invalid original support | Anchor A began partway through the rebound. Start at the wick low that launches the rebound. |
| EU-12 | Check 15M or route to human review | The original 1H trigger failed review and there are too few 1H candles to assess the setup reliably. Look for a 15M entry or escalate to a human reviewer in the product. |
| EU-13 | Good candidate and support reference | Look for a clear support zone with two or three visible price reactions like this example. Volume qualification remains unverified in the source data. |
| EU-15 | Invalid original support | Anchor A began partway through the rebound. Apply the same wick-low correction as EU-04. |
| AU-02 | Liquidity review | Confirm Daily liquidity and consider passing when the market is materially thin. Missing Daily volume leaves liquidity unverified. |
| AU-05 | Invalid | The support for the pullback in this bearish channel should rise from the swing low into a later higher low. |
| AU-09 | Invalid original support | Anchor A must sit on the wick low that launches the rebound. Use the reviewer's markup for the origin, slope, and breakout zone. The Daily range tilted upward and needs a broader structure review. |

The reviewer marked all three original support drawings invalid. For the next case, draw from the rebound's wick low through a later confirmed higher wick low before evaluating the breakout.

On the original charts, `INV` marks the pullback high plus one frozen zone width. The replay treated that level as a hypothetical stop when calculating gross R. The reviewer flagged the stop distance as too tight. Invalidation, stop-loss, and take-profit zones will be defined on upcoming review days.

## Original replay performance

The signal close is the reference entry. The prior impulse low is the target. A move to the pullback-high invalidation is scored as -1R. Planned reward to risk uses the distance from the signal close to those two levels. All results are gross and use the original drawings. The five unresolved cases are marked at the close of their 24th observed 1H bar for the optional time-exit view. It uses the same bid data and assumes the reference entry and exit prices. No demo fills, spread, commissions, or slippage are included. These selected historical examples are a review sample. Revised anchors, breakout volume, Daily liquidity, and the extended review window remain unverified.

| Sample | Prior low first | Invalidation first | Unresolved | Target first among resolved | Average planned reward to risk | R at level touches | R with 24-bar closes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EUR/USD | 3 | 10 | 2 | 23.1% | 2.47:1 | -4.67R | -4.14R |
| XAU/USD | 9 | 3 | 3 | 75.0% | 1.04:1 | +6.78R | +5.94R |
| All original cases | 12 | 13 | 5 | 48.0% | 1.75:1 | +2.11R | +1.80R |
| Exclude the two invalid cases | 11 | 12 | 5 | 47.8% | 1.77:1 | +2.93R | +2.62R |
| Also set aside drawing, Daily, and liquidity flags | 9 | 9 | 5 | 50.0% | 1.40:1 | +2.83R | +2.52R |

## Case results

The bar count starts with the first completed 1H bar after the signal. Dates use Seoul time.

| Case | Signal date | Original replay outcome | Planned reward to risk | Gross R with 24-bar close rule |
| --- | --- | --- | ---: | ---: |
| EU-01 | 2020-02-15 | 24-bar close | 0.09:1 | -0.15R |
| EU-02 | 2021-06-22 | Invalidation first (12 bars) | 2.88:1 | -1.00R |
| EU-03 | 2021-10-04 | Invalidation first (7 bars) | 2.11:1 | -1.00R |
| EU-04 | 2022-01-31 | Invalidation first (3 bars) | 2.96:1 | -1.00R |
| EU-05 | 2022-05-17 | Invalidation first (5 bars) | 1.57:1 | -1.00R |
| EU-06 | 2022-09-26 | 24-bar close | 1.70:1 | +0.68R |
| EU-07 | 2023-05-26 | Invalidation first (1 bars) | 1.60:1 | -1.00R |
| EU-08 | 2023-12-06 | Prior low first (1 bars) | 0.66:1 | +0.66R |
| EU-09 | 2024-02-07 | Invalidation first (3 bars) | 3.83:1 | -1.00R |
| EU-10 | 2024-04-15 | Prior low first (5 bars) | 3.10:1 | +3.10R |
| EU-11 | 2024-06-12 | Invalidation first (4 bars) | 1.32:1 | -1.00R |
| EU-12 | 2024-10-07 | Invalidation first (6 bars) | 2.88:1 | -1.00R |
| EU-13 | 2024-10-12 | Prior low first (22 bars) | 1.57:1 | +1.57R |
| EU-14 | 2024-11-25 | Invalidation first (6 bars) | 2.26:1 | -1.00R |
| EU-15 | 2025-01-06 | Invalidation first (2 bars) | 8.49:1 | -1.00R |
| AU-01 | 2020-03-16 | Prior low first (3 bars) | 0.59:1 | +0.59R |
| AU-02 | 2020-09-22 | Prior low first (22 bars) | 2.91:1 | +2.91R |
| AU-03 | 2020-09-25 | Prior low first (22 bars) | 1.56:1 | +1.56R |
| AU-04 | 2021-02-19 | Prior low first (1 bars) | 0.45:1 | +0.45R |
| AU-05 | 2021-03-03 | Prior low first (2 bars) | 0.18:1 | +0.18R |
| AU-06 | 2021-06-18 | Prior low first (7 bars) | 0.49:1 | +0.49R |
| AU-07 | 2021-09-11 | 24-bar close | 0.48:1 | -0.22R |
| AU-08 | 2021-09-17 | Prior low first (15 bars) | 2.78:1 | +2.78R |
| AU-09 | 2021-11-03 | Prior low first (1 bars) | 0.19:1 | +0.19R |
| AU-10 | 2022-05-12 | Prior low first (5 bars) | 0.63:1 | +0.63R |
| AU-11 | 2022-07-07 | Invalidation first (1 bars) | 0.88:1 | -1.00R |
| AU-12 | 2022-07-19 | 24-bar close | 0.46:1 | -0.29R |
| AU-13 | 2023-05-19 | Invalidation first (4 bars) | 2.49:1 | -1.00R |
| AU-14 | 2024-01-18 | Invalidation first (3 bars) | 0.87:1 | -1.00R |
| AU-15 | 2024-10-09 | 24-bar close | 0.67:1 | -0.34R |

## Source decision

The [MVP feed decision](../../research/mvp-feed-evaluation.md) records ongoing feed roles, usage rights, and the designated offline replay procedure. The observations below describe this review.

The TradingView connection returned roughly 5,000 1H candles per requested spot feed. The sample available through that connection started in January 2026 and yielded too few distinct setups for a balanced 15-per-pair review. The desktop replay connection was also unavailable. HistData provided a shared archive for both pairs. Its historical M1 bid quotes were aggregated into 1H, 4H and Daily bars for 2020-2025 with 2019 for indicator warmup. The selected dates span February 2020 to January 2025.

The archive supplies historical bid prices. The review had no usable breakout-volume field or ask-side cost evidence. Future TradingView reviews should record the exact provider symbol and available volume type for both instruments. [TradingView intraday history limits](https://www.tradingview.com/support/solutions/43000480679-historical-intraday-data-bars-and-limits-explained/), [TradingView volume availability](https://www.tradingview.com/support/solutions/43000481397-the-volume-indicator-on-my-chart-looks-odd-or-displays-zero-or-n-a-values/), [HistData field specification](https://www.histdata.com/f-a-q/data-files-detailed-specification/).
