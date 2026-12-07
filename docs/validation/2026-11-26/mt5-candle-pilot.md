# MT5 completed-candle pilot

The demo instruments are EUR/USD and XAU/USD. The probe requests up to 600 completed candles plus the current candle for each of M15, H1, H4, and Daily. It captures one bid and ask per instrument for the spread snapshot and retains broker chart price mode, tick volume, real volume, and historical spread points. The current candle is excluded from completed-bar checks. Historical spread points and the current bid/ask spread describe different observations.

## Collection and verification

1. Connect MT5 Desktop to `OANDA_Global-Demo-1`. Run **CaptureOandaDemoCandles** from **Navigator → Scripts** on any chart. It writes `mt5-candles-*.csv` under **File → Open Data Folder → MQL5 → Files**.
2. Compare the snapshot with the expected latest completed bars at observation time. Run the open-session grid check with the session's server offset. For the November 26 test, the working offset is UTC+02:00.

   ```bash
   python scripts/check_mt5_candles.py path/to/capture.csv --server-offset-hours 2
   ```

3. Review timestamp gaps against the symbol's session and holiday calendar. The snapshot checker surfaces gaps for review. [OANDA Global Markets sessions](https://www.oanda.com/bvi-en/cfds/hours-of-operation/) · [Holiday hours](https://www.oanda.com/bvi-en/cfds/holiday-trading-hours/)
4. Observe when the prior bar moves from current to completed around an active close. A single snapshot can establish which bars are present at its observation time. Delivery delay needs observations around the close. Recovery needs a separate interruption and reconnect test.

## Setup replay

After a feed-quality pass, freeze the existing V2 rules. Replay directional continuation and sideways range breakout using only completed MT5 candles visible at each cutoff. Record the Daily and H4 context, trigger timeframe, frozen anchors or range edges, wick/body evidence, volume evidence, and measured or unavailable spread. Compare the agent's decision with an independent human assessment. Attach later follow-through and outcomes after logging the initial decision. Preserve the decision reason and failure category for future reinforcement-learning work. The prospective evaluation window in the MVP scope stays held out from tuning.

## Verification to date

MetaEditor compiled the exporter and unattended publisher with zero errors and warnings. The snapshot checker passed synthetic scenarios for current-bar exclusion, a stale grid, invalid OHLC, duplicates, gaps, spread calculation, and missing series. The 19 existing bias and trendline-anchor tests passed.

## Broker demo results

The [initial export](mt5-candles-1795698085.csv) contained zero candles because the account did not expose the bare EURUSD and XAUUSD names. The revised export resolved `EURUSD.sml` and `XAUUSD.sml` and included the available `USDCHF` chart as an additional instrument. The [completed snapshot](mt5-candles-1795698594.csv) contains 600 completed bars per series, across 12 series. Each series had the expected current and previous bars at the 13:10:24 UTC evaluation time. No OHLC, timestamp ordering, duplication, or grid errors were found. Gold's recent M15 and H1 gaps were at the overnight session break. Full historical session coverage and close-to-delivery timing remain unverified.

All three symbols reported `SYMBOL_CHART_MODE_LAST`. Preserve this price basis in later comparisons. The snapshot bid/ask spreads were 0.8 pips for EUR/USD and 0.490 USD/oz for Gold. The [separate USD/CHF quote run](mt5-quote-capture-USDCHF-1795698095.csv) had 240 successful observations, 70 distinct quotes, and a spread of 1.2–1.6 pips with a 1.5-pip median. The later multi-symbol snapshot did not return a usable USD/CHF bid/ask row.

## V2 bias at the capture

The [V2 result](mt5-v2-market-bias-1795698594.json) uses the existing default classifier and completed candles. H4 is the directional continuation gate. Daily is context. M15 and H1 classifications are diagnostic.

| Instrument | M15 | H1 | H4 | Daily |
| --- | --- | --- | --- | --- |
| EUR/USD | Sideways | Neutral | Sideways | Neutral |
| Gold | Sideways | Neutral | Neutral | Bearish |
| USD/CHF | Neutral | Neutral | Neutral | Neutral |

Neither MVP instrument met the directional continuation H4 gate at this cutoff. A sideways market reading does not establish a valid range, frozen boundaries, or a qualifying breakout. The two end-to-end setup replays remain pending.

## Unattended feed

[OandaDemoFeed](../../../scripts/OandaDemoFeed.mq5) is installed as a read-only Expert Advisor. Attach it to one chart once, or use the [startup configuration](../../../scripts/mt5-demo-feed.ini) with MT5's `/config` option on terminal launch. Keep Algo Trading disabled. The publisher writes a temporary file, then replaces `MQL5/Files/mt5-agent-snapshot.csv` every 15 seconds while MT5 runs. The consumer rejects interrupted or stale snapshots and waits for the expected completed bar when a timeframe rolls over. These intervals are pilot settings.

```bash
python -m scripts.mt5_market_bias
python -m scripts.mt5_market_bias --watch
```

The first command reads the latest snapshot on demand. The second command emits a JSON line for each changed candle or availability state. Consumers can inspect individual timeframe availability in partial results. The clock conversion uses the New York daylight saving schedule as a pilot assumption. A server-offset override is available. This pilot does not confirm execution eligibility, market calendar coverage, or recovery across a terminal restart.

The watcher detected a synthetic replacement snapshot and reported an interrupted connection without a manual pull. The already-running MT5 session did not publish a recurring snapshot after the startup attempt. Live verification is pending one-time attachment of the collector to a chart in that session.
