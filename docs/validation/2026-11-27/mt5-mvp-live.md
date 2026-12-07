# OANDA MT5 live EUR/USD and gold check

After the read-only publisher was attached to a chart, its 09:08:08 UTC snapshot contained quotes but no synchronized candle series. The live reader returned unavailable. By 09:08:37 UTC the publisher supplied all eight requested candle series, and the reader returned available. This verifies recovery from the initial history loading on chart attachment. A terminal restart and network interruption remain to be tested.

| Instrument | Bid | Ask | Spread |
| --- | ---: | ---: | ---: |
| EUR/USD | 1.09633 | 1.09642 | 0.9 pip |
| Gold | 3683.545 | 3683.855 | USD 0.310 per ounce |

The table uses the 09:09:22 UTC snapshot, read two seconds after publication. The reader also validated a complete snapshot at 09:09:07 UTC. Using the pilot UTC+02:00 conversion, latest whole-second quote ages were zero for EUR/USD and one second for gold. At 09:08:37 UTC both timestamps appeared one second ahead of the observation. This limits quote-age interpretation. Candle results use the existing pilot UTC grid.

| Timeframe | Latest completed close UTC | EUR/USD V2 | Gold V2 |
| --- | --- | --- | --- |
| M15 | Nov 27 09:00 | Sideways | Bullish |
| H1 | Nov 27 09:00 | Neutral | Bullish |
| H4 | Nov 27 06:00 | Neutral | Neutral |
| D1 | Nov 26 22:00 | Bearish | Bearish |

Each series had 600 completed candles and matched the latest expected bar. The reader found no invalid, duplicate, out-of-order, or off-grid bars. Both instruments had neutral H4 bias, so neither passed the directional continuation gate. Gold showed recent M15 and H1 timestamp gaps around the session breaks. Full historical session coverage and delivery delay across a bar close remain open.

Verification used the live `mt5-agent-snapshot.csv`, the existing `scripts.mt5_market_bias.analyze` reader, and the configured pilot server offset.

## 18:15 Seoul M15 rollover check

MT5 logged a clean shutdown at 18:12:09 Seoul time, before the 18:15 M15 boundary. The last snapshot was from 18:12:07 and still held the bar that closed at 18:00 as the latest completed M15 candle for both instruments. At 18:20:38 the live reader rejected that snapshot as stale and withheld bias. This verifies stale-input blocking after a shutdown. The delay for the 18:15 candle cannot be measured from this run.

MT5 restarted at 18:20:59 Seoul time and automatically loaded the attached publisher. At 18:21:09 the prior file was still stale and bias remained blocked. The snapshot timestamped 18:21:33 returned available, with 600 completed candles per series and the 18:15 M15 bar for both instruments. This verifies recovery after this terminal restart. Network interruption recovery and uninterrupted candle delivery timing remain open.

| Instrument | Open | High | Low | Close | Tick volume | M15 V2 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| EUR/USD | 1.09644 | 1.09674 | 1.09604 | 1.09615 | 2,250 | Sideways |
| Gold | 3677.645 | 3685.390 | 3677.315 | 3681.175 | 4,715 | Bullish |

Both H4 readings remained neutral. The snapshot spreads were 0.9 pip for EUR/USD and USD 0.190 per ounce for gold.

## 18:30 Seoul M15 delivery timing

A read-only watcher polled the publisher's snapshot file every 250 ms around the 18:30 close on November 27. The snapshot 11 seconds before the close still contained the 18:15 candle as the latest completed bar. The first snapshot containing the new completed candle for both markets was published at 18:30:04 Seoul time. The file modification time was 4.465 seconds after the boundary. The existing live reader validated both M15 series.

| Instrument | Completed close | Closing price | Tick volume | M15 V2 | Published after close |
| --- | --- | ---: | ---: | --- | ---: |
| EUR/USD | 18:30 Seoul | 1.09625 | 1,713 | Sideways | About 4.5 seconds |
| Gold | 18:30 Seoul | 3678.590 | 4,581 | Bullish | About 4.5 seconds |

This is one uninterrupted live observation of the local publisher, including its update interval and file write time. Network interruption recovery and full historical session coverage remain open.
