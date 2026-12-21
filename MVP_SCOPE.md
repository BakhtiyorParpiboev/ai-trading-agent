# Forex-first MVP scope

## Market data and offline replay

HistData M1 bid is the historical research baseline for EUR/USD and XAU/USD.
New automated runs require a local CSV pack with verified usage rights.
The current recent-feed pilot uses direct, read-only cTrader Open API access.
The demo snapshot passed. Session coverage and recovery are pending. TradingView serves as a
manual chart and Bar Replay reference. See the [cTrader snapshot setup](README.md#read-market-data-directly-from-ctrader)
and the [feed comparison and offline fallback procedure](docs/research/mvp-feed-evaluation.md).

## V2 update after the EUR/JPY replay review

1. Start on the Daily chart with completed candles. Draw and save the prevailing swing structure, relevant trend lines and support and resistance zones, and record the broader market condition. Next, draw and save the 4H structure and relevant zones, and record the V2 bias and visible swing sequence. Use labeled wick-to-wick trend lines, the opposing pullback boundary where visible, and shaded reaction zones. Label the expected break and the prices for risk and reward. Any projected path is a scenario. Then move to the entry timeframe. Use the approved 4H direction for directional continuation and 4H sideways ranges. For 1H and 15M sideways ranges, the frozen range boundary determines direction.
   Set each drawing’s Visibility to its exact analysis interval. Enable only Days 1–1 for Daily, Hours 4–4 for 4H, or Hours 1–1 for 1H. Disable every other interval, including Ticks and Ranges. Switch through all three charts to verify each drawing appears only on its intended chart.
2. Freeze the 1H zone before the trigger. Require a decisive, directional candle body through the zone, with a completed close strictly below the lower support edge for a short or strictly above the upper resistance edge for a long. A close inside or on the boundary fails. Apply the directional wick and relative volume checks. Pass on weak breaks or drift across the zone.
3. When a production V2 signal triggers, present the signal to the human reviewer to set the take-profit (TP) and stop-loss (SL) prices. Keep the signal pending until the reviewer approves the SL and applicable target levels. For setups other than the V2 sideways range breakouts, require at least 2:1 planned reward to risk after estimated costs. Pass when intervening structure leaves insufficient room for the applicable target. Apply the entry-timeframe risk limits below.
4. Freeze SL and target levels before entry. For the sideways setup, follow its partial-exit rules below; for other setups, close on the first touch of TP or SL. A change of structure updates the analysis only. Follow every V2 position until all of it is closed, regardless of elapsed time. If available history ends first, record the remaining position as unresolved. The five-bar reveal is an evidence checkpoint. Save the initial Daily, 4H and entry-timeframe charts, then the exit chart with the original levels, UTC entry and exit evidence, elapsed time, exit reason, and realized R. For an intrabar exit on hourly data, report the triggering candle's time window unless finer data confirms the exact time.

## V2 rule revision after Day 5

Retain the default 4H V2 classifier and record the reviewer's 1H market-condition label alongside its output. For a bearish continuation, anchor support at the rebound-origin wick and a confirmed higher wick low. Look for two or three clear reactions. Freeze the anchors, zone width, reference levels and reviewer decision before revealing at least five completed 1H bars. Keep the same levels throughout that reveal. Route sparse 1H evidence to a 15M check or human review.

A qualifying short needs a completed red body break below the zone, a lower wick no longer than the body, and verified relative volume. Apply Daily structure, liquidity, news and risk checks before approval. A move above the defining 1H lower high changes the bearish structure assessment. A completed 1H close below the latest higher low confirms the opposite structural change in an uptrend. See the sizing and macro sections for the risk tiers and event windows.

Reserve 21–27 December 2026 and 4–17 January 2027 UTC on EUR/USD and XAU/USD for independent evaluation. Quarantine the exposed window of 23 November–18 December 2026 UTC. EU-13 and AU-09 are previously reviewed development examples. [Day 5 frozen charts and review decisions](output/pdf/day5-v2-frozen-replay.pdf).

The demo covers EUR/USD and XAU/USD. The strategy uses 4H candles for directional bias, Daily candles for broader context, and 1H or 15M candles for directional continuation entries. For sideways ranges, use a 1H trigger for a 4H range, and use the range timeframe for 1H and 15M ranges. The qualifying breakout close is the entry signal. The first scanner setup to implement and replay is the 1H line-zone breakout. M5 is used in V2 for data freshness and clock synchronization checks. M5 strategy support is deferred to V3.

## Confirmed strategy rules

- Use V2 for the primary 4H directional bias. For directional continuation, a bearish reading permits shorts, a bullish reading permits longs, and a neutral or sideways reading blocks entry. A clear Daily conflict also blocks directional continuation. For 1H and 15M sideways ranges, the frozen range boundary determines trade direction. For 4H sideways ranges, require the Daily and broader 4H trend to align with the breakout.
- For a V2 1H line-zone breakout, a qualifying completed directional body crossing and close beyond the frozen in-channel zone triggers entry review at that close.
- Before approving a setup, record the expected price path and the alternative path that would prompt reconsideration. The reviewer chooses Reject, Wait, or Confirm and records a short reason.

For 1H resistance, connect two distinct swing-high wicks. For support, connect two distinct swing-low wicks. Price must visibly move away after the first reaction and return for the second. Two local pivots within the same tight candle cluster count as one reaction. Candle spacing alone cannot confirm independent swings.

### V2 sideways range breakout

Review completed Daily and 4H candles for trend, bias, and nearby support and resistance that could affect the trade. Include material conflicts, levels, and any observed higher-timeframe sideways condition in the notification so the human can weigh them.

For sideways ranges formed on 1H or 15M, higher timeframe bias and agreement are context for human review. They do not block the setup. A support break can qualify for a short even with bullish bias, and a resistance break can qualify for a long even with bearish bias. For a range formed on 4H, keep the Daily and broader 4H trend alignment check. The breakout must follow the aligned healthy trend into the consolidation, even though its trigger is on 1H.

Identify the local sideways range and freeze its support and resistance before the breakout. A qualifying breakout needs a completed bullish body crossing and closing strictly above the outer resistance edge for a long, or a completed bearish body crossing and closing strictly below the outer support edge for a short. Apply the directional wick check to that same candle. A wick-only crossing, a failed wick check, or a close on the boundary or back inside the range leaves the decision at Wait for a fresh qualifying break.

| Where the range forms | Breakout candle | Entry signal |
| --- | --- | --- |
| 4H | 1H | At the qualifying 1H close, with Daily and broader 4H trend alignment. |
| 1H | 1H | At the qualifying 1H close. |
| 15M | 15M | At the qualifying 15M close. |

The qualifying breakout candle confirms the setup at its own close. Use that close as the signal time and proceed to entry review immediately. Later candles are follow-through evidence.

Send the notification after the trigger candle closes. Identify the instrument, zone, trigger timeframe, direction, close result, and material Daily or 4H context. A qualifying close opens entry review. A failed break leaves the setup waiting for a fresh trigger. The human chooses **Reject**, **Wait**, or **Confirm**. Orders remain manual and require the applicable risk and approval checks.

BTC reference (Binance BTC/USDT, November 2026). The shaded 1H chart shows the local range and the first downside excursion failed to hold. Evaluate each fresh break at its own 1H close against the frozen support. The later move marked by the white box shows follow-through below support.

Use the same entry-timeframe risk limits as healthy trend trades. The human sets the entry and SL after the signal, using the last structural swing low as the long stop reference or the last swing high for a short. Use the distance from entry to the initial SL as 1R. At entry, set TP1 at 0.5R in the trade direction and TP2 at 1R. Close 50% of the original position at TP1 and the remaining 50% at TP2. If SL is hit first, close the whole position. After TP1, keep the original SL on the remaining half. Record each partial fill, costs and realized R based on the original position risk. Review costs, news, liquidity and account exposure before approval. The user makes the final trade decision and places orders manually.

The partial exit is intended to secure some profit sooner and reduce exposure and worry on this lower-confidence setup. Compare overall P&L against the previous single exit in backtesting. Before costs, both targets produce +0.75R in total; TP1 followed by the original stop produces -0.25R, and the stop before TP1 produces -1R. Execution costs and slippage affect actual results. When one candle touches the stop and a target and the order is unknown, mark the replay outcome as ambiguous.

### V2 healthy bullish channel entry

The bullish continuation uses the corresponding long setup in a healthy uptrend. Draw descending internal resistance from the wick high that starts the pullback through a later confirmed lower wick high. Freeze the line and zone. A completed green body must cross resistance and close above the upper edge, with an upper wick no longer than its body. Use the qualifying breakout candle close as the signal time. Apply the same relative-volume, Daily context, liquidity, news, risk and reviewer checks.

### V2 healthy bearish channel entry

Review one historical snapshot at a time. Show the screenshot, market bias, market condition, and short reason in that order. Use a bearish 4H V2 bias and a healthy descending channel with an orderly pullback. Draw the rising internal 1H support from the actual swing low that starts the pullback to a later confirmed higher low. Freeze the line and zone before the signal. Require a completed red candle to cross the frozen support with its body, close below the zone, pass the short-side wick rule, and show high volume relative to comparable completed candles from the same feed. Use the qualifying breakout candle close as the signal time. Fibonacci can describe the pullback depth. Entry approval also requires the project's liquidity, news, risk, and human review steps.

The original 30 snapshots that used the prior five-bar extreme are excluded from supervised labels. The June 25 and September 1 EUR/USD replacements are human-approved references. The later two-pair review and case dispositions are recorded in [the V2 review log](docs/validation/2026-11-20/v2-case-review.md).

Use EU-13 as the visual reference for clear support with two or three visible price reactions. When too few 1H candles are available to assess the setup reliably, check for a 15M entry or route the case to human review, as in EU-12.

## Demo acceptance

Replay historical candles using only information available at each decision time. Show a candidate for an aligned, confirmed single-candle body break with qualifying volume. For directional continuation, a wick-only break, a multi-candle drift across support, a break against the 4H bias, or a clear Daily and 4H disagreement fails the setup. Test both directions for 1H and 15M sideways ranges and test the Daily and broader 4H alignment gate for 4H ranges. Verify that the alert is sent after the trigger candle closes and that a qualifying close opens entry review. Record Reject, Wait, or Confirm. In replay, show the subsequent five or more completed 1H candles in a follow-through view with the original anchors and levels. Reveal that view after logging the initial assessment so later candles cannot change the original evidence. After human approval, allow a manual demo fill to be recorded and verify that it appears in the journal linked to the original proposal and decision.

## V1 candle-count reference

Retain the V1 candle-count algorithm and settings for comparison and historical reproduction. Its labels and missing-data state have no effect on V2 eligibility. Use completed candles only. Green means close > open, red means close < open, and equal open and close is neutral. Neutral candles remain in the denominator. Insufficient history produces an unavailable V1 reading.

Keep separate configurable lookbacks and thresholds for each timeframe. Current provisional research settings are:

- 4H uses the last 100 completed candles. Strictly more than 65% red means short (66 or more). Strictly more than 65% green means long. Otherwise classify flat.
- Daily uses the last 16 completed candles. Strictly more than half red means short (9 or more). Strictly more than half green means long. Otherwise classify flat, including an 8/8 split.

The user intends to revisit lookbacks after further research. Neutral candles stay in the denominator. Directional thresholds must be at least 50% and below 100%, using strict greater-than comparisons.

100 four-hour candles represent 400 trading hours, or 16 days and 16 hours if continuous. Sixteen daily candles are an approximate separate lookback. Market closures and provider candle boundaries affect calendar coverage. Validate alignment against the selected data feed.

V1 frequency ignores body size. A series with more small red candles can still rise on fewer large green candles. Put V1 readings in comparison diagnostics when useful.

## Daily structure and liquidity

Review Daily structure over more than 16 completed candles and include the latest completed Daily candle available at the decision time. Assess swing progression and whether a range tilts upward or downward. An ascending range can lean bullish even when the classifier reads sideways. Show that distinction and ask the human to assess the conflict when direction is uncertain. A clearly opposing Daily direction blocks directional continuation entries. The exact chart lookback remains open.

Check whether available feed activity and spread evidence support normal liquidity. Skip materially thin conditions and send ambiguous or unavailable liquidity evidence to human review. Missing volume alone leaves liquidity unverified.

## Line and zone anchoring

The marked 4H chart shows selected swing highs forming descending resistance and selected swing lows forming a lower descending boundary. The circled points use visible extremes and span multiple swings. This chart illustrates anchors for the broader channel; entry lines must also be identified on the chosen 1H or 15M timeframe.

Approved replay algorithm for v2-frozen/2:

1. Detect swing-high and swing-low candidates with a configurable number of completed bars on each side. A pivot is available only after the right-side bars close. Use a defined tie policy for equal highs or lows.
2. Form candidate support lines through two confirmed lows and resistance lines through two confirmed highs. Use wick extremes as the initial proposed anchor prices. Project using candle indices, with the slope fixed from those two anchors.
3. Score candidate lines using later touches within a configurable price tolerance, spacing between touches, recency, and body violations. Two points define a candidate; additional independent touches strengthen it. For replay use the V-01 tie break below and retain spacing and recency for review.
4. Represent a zone as a tolerance band around the selected line. The width must use an explicit instrument-aware parameter or historical volatility measure. Use the frozen V-02 half-width below.
5. Freeze the selected anchors and zone before evaluating the breakout candle. Store the anchor times, prices, confirmation times, and parameter version. Future candles must never redraw the historical decision.

For the V2 bearish continuation setup, start at the confirmed swing low that launches the 1H rebound and project through a confirmed higher low. Use the swing extremes and prefer a line that tracks the pullback's lower boundary and respects the visible reactions. A line that starts midway up the move, slopes down, or skips the first convincing break fails this setup. Apply the AU-09 markup as a review reference for the origin, slope, and break zone. Store the original and revised annotations when a reviewer corrects a drawing.

Reference: [Marked XAU/USD 4H swings](https://www.tradingview.com/x/qEz2OevD/).

## Convincing body break

For each completed candle with open O, high H, low L, and close C:

- Body B = abs(C - O).
- Upper wick U = H - max(O, C).
- Lower wick W = min(O, C) - L.

The user's direction-specific fake-breakout rule is:

- For a short breakout, reject the candle when lower wick W > body B.
- For a long breakout, reject the candle when upper wick U > body B.

Compare only the specified wick for that direction. Equality is allowed by the user's strict greater-than wording; record this interpretation for review. A zero body cannot provide the required directional body break. Passing the wick check still requires the body-crossing and close conditions below. These measurements describe candle geometry.

A directional continuation short candidate requires bearish 4H bias, a red candle, a body crossing the support boundary, and a close below the zone's lower edge. A long candidate reverses these conditions at resistance. A wick-only excursion fails. A candle entirely beyond the zone after a gap does not by itself demonstrate a body crossing. Evaluate both endpoints at the trigger index. Open at or behind the near edge and close strictly past the far edge.

For the V2 short, record the breakout candle's volume, the feed and volume type, the comparison window, and whether volume qualified. Price-only candles and missing volume leave the volume gate unverified. Record the exact provider symbol and verify which timeframes provide volume. Use TradingView as a manual reference and a permitted feed for programmatic volume checks. Label tick volume as a feed activity measure when that is what the feed supplies. Volume and liquidity thresholds still need to be validated.

### V2 in-channel breakout

- Evaluate the completed trigger candle against the frozen in-channel zone. A directional body crossing, close beyond the outer edge, and passing directional wick check qualify the technical breakout at that close when the break is clear. The prior two or three candle bodies can inform visual review. Their sizes are optional context.
- The human can choose Wait if more evidence is needed. Record any later follow-through separately from the original signal time.
- A wick-only excursion fails the breakout check. Review each break against the specific in-channel line it crosses. In the annotated October EUR/USD example, the first white box marks the break of the original red rising support. The second marks a later break of the separately drawn rising support under the rebound.
- In the historical September EUR/JPY review, the bearish candle closed at 179.579 after the 179.690 break close, stayed below rising support, and had a 0.008 JPY lower wick against a 0.111 JPY body. The reviewer chose 179.579 for the short in that review.
- In production, require human review of the zone, the breakout evidence, and the entry decision. Record the crossing, breakout close, and any later follow-through separately, with the reviewer's decision and reason. Full trade approval still requires the broader context, liquidity, volume, news, and risk checks where applicable.

### Compression breakout target

Measure the widest vertical price span of the marked compression before entry. Project one such span in the breakout direction from the marked projection origin. Show the width, origin and projected target as a reference for the reviewer who sets the production TP and SL. Record the projection separately from the human-selected prices. Apply the existing net reward-to-risk check to the actual entry, stop and target.

## Risk and position sizing

Use current account balance for the total planned stop loss including estimated round-trip costs. The entry timeframe sets the budget for the entire position, including both halves of a sideways trade. M5 uses 0.1%, M15 uses 0.2% and H1 uses 0.4%. On a $10,000 balance the limits are $10, $20 and $40 respectively. M5 remains a future strategy timeframe. Use 1R for the final sideways target and require 2:1 after costs for healthy trend continuation.

At the signal close, calculate ATR(14) from the completed entry-timeframe candles. Use ATR as a price-volatility measure and assess liquidity through spread and feed activity. For a draft stop, use a confirmed swing low for a long or swing high for a short and apply the configured ATR buffer outside that swing. Use the approved reward and partial-exit rules to propose targets. The reviewer can enter their own stop and targets and see an updated size and risk check before approving them. [ATR sizing and review workflow](docs/validation/2026-12-19/atr-sizing-review.md)

Size the position using the distance to the stop, the instrument's value per unit of price movement, account-currency conversion where needed, and estimated spread, fees, and slippage. Round size down to the permitted increment. If the minimum size, costs, or available inputs prevent a reliable position within the chosen budget, pass or hold for review. Record the sizing base, selected risk percent, reason for the tier, risk amount, size, and cost estimates with the proposal.

## Post-entry trade management

Manage open longs and shorts with the frozen TP and SL, applying the two targets and partial close specified above for the sideways setup. Log changes in market structure as observations. Preserve the entry levels throughout the replay.

In an existing 1H uptrend, track the latest higher low. In the reviewed example, price breaks the trendline on reviewer-observed high volume and reaches the marked lower-high area. A completed 1H candle closing below the latest higher low confirms the bullish-to-bearish change. A wick below followed by a close back above leaves this confirmation pending. Record the 1H structure separately from the 4H V2 bias.

## Macro-news entry filter

The following event list and affected-asset mapping are supplied by the user as strategy requirements. USD events apply to EUR/USD and XAU/USD in this MVP. Preserve the broader mappings for later expansion.

| Event | User-specified affected assets |
| --- | --- |
| FOMC Interest Rate Decision | All USD pairs, Gold, SPX500, BTC |
| Fed Chair Press Conference | All USD pairs, Gold, SPX500, BTC |
| FOMC Economic Projections / Dot Plot | USD, Gold, Stocks |
| CPI / Core CPI | USD, Gold, SPX500, BTC |
| NFP (Non-Farm Payrolls) | USD, Gold, SPX500 |
| Core PCE Price Index | USD, Gold, SPX500 |
| ECB Interest Rate Decision | EURUSD |
| BoE Interest Rate Decision | GBPUSD |
| BoJ Interest Rate Decision | USDJPY |
| Major Fed Chair Speeches | USD, Gold, SPX500 |
| FOMC Meeting Minutes | USD, Gold, SPX500 |
| US GDP (Advance) | USD, SPX500 |
| Initial Jobless Claims | USD, Gold |

For every listed event affecting the instrument, the entry restriction begins exactly four hours before its scheduled announcement. Use the same four-hour lead time for all listed events. Apply each event's instrument mapping above. The listed GBP and JPY events become applicable when those instruments are added.

For each proposed entry, review scheduled macro catalysts through eight hours ahead and the fundamental context available at the decision time. Show the affected instrument, release time in Seoul time, proximity, and expected relevance to the thesis for human review. Events between four and eight hours ahead are review context. The established entry restriction starts at four hours for a listed and applicable event.

In production, use current calendar sources to verify the full eight-hour window and record the source and check time. Treat gaps in historical coverage as unverified.

The agent displays NEWS BLOCKED, the event name, scheduled time, affected instrument, and time remaining during the pre-release window. Technical analysis can continue while eligibility is blocked. Recheck the news state when a candidate is reviewed and before a planned manual entry, so an earlier approval cannot hide a restriction that has since started. The user handles the final take-or-pass decision and places demo orders manually.

At the scheduled release time, the pre-release restriction ends. The interface asks the user to assess conditions and make the take-or-pass decision. Reaching the release time never initiates an order. No automatic post-release waiting period has been chosen. Any other applicable event whose four-hour window is active still blocks entry eligibility.

Store event times in UTC and display Seoul time. Track separately scheduled announcements, such as the rate decision and press conference, individually. Combine overlapping restrictions. Recompute restrictions when the calendar changes and retain the event version used in each recorded decision. Display unavailable or stale calendar data as NEWS UNKNOWN; the user must assess news before making a decision. Preserve retrospective fill records even when a trade breached the rule, and record the breach for journal review.

## Decision sequence and audit record

1. Read valid completed candles available at the decision time. Check required history and freshness. If the quote is stale, keep the valid candle-based assessment visible, label the quote stale, and let the reviewer verify the current quote. Entry still requires a fresh quote at preflight. If higher-timeframe volume is missing, name the affected timeframe and the missing evidence so the reviewer can verify it and decide how to proceed. Evidence that a setup requires must be verified before confirmation.
2. Draw and save Daily swing structure, trend lines and relevant zones. Then draw and save the 4H structure and zones and calculate the V2 4H bias. Complete both before assessing an entry that requires their alignment. Apply Daily and 4H alignment checks to directional continuation and sideways ranges formed on 4H. For 1H and 15M sideways ranges, use the available Daily and 4H context. If required context is missing, an alert may still show the breakout with its context explicitly marked incomplete. Report any observed higher-timeframe sideways condition. Store V1 counts as comparison diagnostics when required.
3. Select and freeze the entry-timeframe line or zone using only confirmed historical anchors. Store its defining prices and timestamps.
4. Evaluate the completed trigger candle for direction, body crossing, a close strictly beyond the outer edge, and the direction-specific wick rule. Send the notification after that candle closes. Use the qualifying breakout close as the signal time and move directly to entry review. For the V2 short, verify relative volume on the crossing candle and review Daily liquidity separately.
5. Present the evidence, proposed entry price, setup, expected and alternative price paths, and the agent’s 1–100% setup quality score. Show technical qualification, liquidity, risk, and news status separately, including the broader macro and fundamental review window. The reviewer assesses the current execution price, spread, estimated slippage, and the trade plan before approving manual entry. The reviewer chooses Reject, Wait, or Confirm. Reject closes the candidate. Wait parks it until the next expected trigger candle close and blocks entry from that signal. At that close the old signal expires, and a new candidate requires a qualifying trigger. A repeated excursion on a locked range is ineligible until V-07 rearms it. Record the choice and time.
6. On Confirm, the reviewer records the reward-to-risk ratio, TP and SL zones, and a short reason. For sideways trades, use the two targets defined above and calculate net reward to risk across both position halves. Validate the levels against the planned entry and calculate position size. Recalculate if the reviewer revises a level before entry. Store and freeze the approved levels. Recheck current eligibility, including the applicable balance risk limit and four-hour news restriction, before the reviewer places the order manually.
7. The agent monitors the applicable frozen exit levels. The human takes over when the agent is unavailable. For sideways trades, log each partial exit and the stop or final target on the remaining position; for other trades, log the first touch of TP or SL. Record any remaining open position as unresolved at the end of available data. Record manual demo fills, costs, corrections, and outcomes in the journal. Link every fill to its proposal and decision. Keep scanner-rule versions and original evidence for later replay and AI feedback.

Consider automated entry-price quality and expected-trade quality scores in V3 if autonomous order placement is approved. [V3 score proposals](docs/setup-quality-scoring.md#v3-score-proposals)

## Acceptance examples

- A BTC/USD 15M downside breakout that closes at 60.333 triggers short entry review at that close if its bearish body crosses frozen support, the close is strictly below the outer support edge, and the lower wick is no longer than the body. The human can then choose Reject, Wait, or Confirm.
- For the V1 diagnostics, 66 red 4H candles out of 100 classify short and 65 classify flat. A flat V1 reading leaves the V2 decision to its own rules.
- For a short candle with body 8, lower wick 9 fails the wick check. Lower wick 3 passes that check even if the upper wick is 10. The remaining breakout conditions still apply.
- For a long candle with body 8, upper wick 9 fails the wick check. Upper wick 3 passes that check even if the lower wick is 10. Equality passes under the current strict greater-than interpretation.
- A listed event at 18:00 Seoul time blocks entry eligibility from 14:00 up to the scheduled release at 18:00. At 18:00 the user assesses conditions manually; another active event window still applies.
- Replaying the same inputs and rule version must reproduce the same classifications. Future pivot-confirming candles and subsequent calendar revisions cannot be used to rewrite what the agent knew at an earlier decision time.

## Remaining decisions

- Calibrate how to place structural stops and identify intervening zones ahead of a 2R target.

- Set the broader Daily structure lookback and confirm the wick-equality interpretation.
- Validate the approved replay parameters on matched feeds. Calibrate a separate Daily liquidity test.
- Select the calendar provider and event-name mapping, including which scheduled Fed Chair speeches qualify as major. Define a measurable calendar freshness threshold. Trade #33 remains a possible news-rule example.

Reference charts: [XAU/USD 4H context](https://www.tradingview.com/x/Vf95loRx/) and [XAU/USD 1H line-zone breakouts](https://www.tradingview.com/x/DaDCQGOU/).

## Multi-timeframe bias comparison

Evaluate V1 and V2 independently on identical completed candles for 1H, 4H, and Daily. V2 supplies the 4H bias for the active workflow and uses signed ER20/50, the EMA50 slope over five candles, and Wilder ADX14. V1 uses its original candle-count settings for comparison. See README.md for evaluation conventions and docs/research/trendline-anchor-research.md for the isolated anchor experiment.

## Approved scanner rules for replay, December 17, 2026

Use `v2-frozen/2` for new experiments. Keep `v2-h1-line-zone/1` for historical comparison.
The following parameters supersede earlier open settings for these experiments.
They carry no live performance claim. Human approval, liquidity, macro, news,
risk, manual orders and frozen exits remain mandatory.

| ID | Rule |
| --- | --- |
| V-01 | Supply the pullback origin before reveal. Require unique wick pivots with two completed bars on either side. Select the correctly sloped second pivot with most later confirmed reactions within the band, breaking ties by earliest second pivot. Reject prior closes through the far edge. Freeze once and retire the line after its first outside close. |
| V-02 | Freeze half-width at 0.15 times ATR(14), using the arithmetic mean of 14 completed true ranges on the setup timeframe. |
| V-03 | For continuation, compare trigger ticks to the median of 20 earlier trading days at the same London or New York local hour. Record both inclusive 1.3× and 1.5× results on one candidate. Below 1.3× fails. At 2× or more flag news and spread review. |
| V-04 | H4 V2 and the latest two confirmed highs and lows must agree. Require HH/HL for longs or LH/LL for shorts, with the protected swing intact on closes. Opposing Daily V2 blocks. Retain human Daily structure review. |
| V-05 | Freeze the highest high and lowest low of the supplied formation. Require two reactions per edge within V-02 tolerance, each closing away, with two intervening bars and an intervening close away from that edge. Never enlarge the range. |
| V-06 | Count completed formation bars before the trigger. M15 requires 12–64, H1 8–48, H4 6–30. Expire beyond the maximum or invalidate on structural failure. A reviewer can retire a broken structure. |
| V-07 | One active range per feed, symbol and formation timeframe. Keep one attempt in review or monitoring. After rejection or full exit require two consecutive completed trigger closes strictly inside the original range before a fresh attempt. A failed initial breakout stays armed. |
| V-08 | H1 and M15 ranges treat missing or opposing higher frames as context only. H4 ranges freeze the preceding healthy H4 trend and protected swing. Use its direction and current aligned Daily V2 at the H1 break. |
| V-09 | Use complete ordered ticks, then contiguous lower bars matching parent extremes, then OHLC bounds. Preserve ambiguity, best and worst gross R, and unresolved positions separately. |
| V-10 | Record absolute trigger body divided by prior trigger-timeframe ATR(14) as evidence only. |
| V-11 | Compare paired spread with the median of 20 earlier local-time samples. At most 1.5× passes spread alone, above 1.5× through 2× needs review, above 2× blocks. Missing baseline or stale quote blocks entry. Keep the candidate visible. |
| V-12 | Freeze chronological development, validation and untouched test boundaries before evaluation. Quarantine November 23 through December 18, 2026 UTC. Reserve December 21–27, 2026 and January 4–17, 2027 UTC for unseen testing only. Keep each case through exit within one window. Exclude previously reviewed cases from untouched tests. Separate setup, symbol, session, timeframe and RVOL results. Account for costs and unresolved cases. |

See the [replay protocol and conflict checks](docs/validation/2026-12-17/scanner.md).
