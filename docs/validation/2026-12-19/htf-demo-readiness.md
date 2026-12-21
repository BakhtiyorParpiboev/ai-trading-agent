# FQ-V2-02 and FQ-V2-08 · H4 and Daily demo readiness

Spotware cTrader demo capture, December 19, 2026 at 15:48 Seoul. EURUSD and XAUUSD were outside their broker sessions. BTCUSD was open and its paired quote was 434 ms old at the end of the read-only capture. BTCUSD exercised the shared data gate; the H1 strategy watcher continues to target EURUSD and XAUUSD. [Measurement evidence](htf-demo-readiness.json)

## Minimum history

| Use | H4 | D1 |
| --- | ---: | ---: |
| V2 bias indicator warm-up | 55 completed candles | 55 completed candles |
| H1 continuation watcher | 100 verified completed candles | 100 verified completed candles |
| H4 sideways replay | 130 H4 candles to cover the 100-candle preceding trend and up to 30 formation bars | 100 verified completed candles |

On the captured data, 54 candles returned insufficient history and 55 yielded V2 indicators. A local gate run with the BTCUSD demo snapshot accepted 100 H4/D1 candles and rejected 99. For the H4 extended sample it accepted 130 and rejected 129.

| Symbol | Valid H4/D1 bars retrieved | Latest H4 130 in the weekly schedule | Latest D1 100 with a New York 17:00 grid and the current weekly schedule |
| --- | --- | ---: | ---: |
| EURUSD | 195 / 171 | 130/130 | 100/100 |
| XAUUSD | 195 / 171 | 130/130 | 89/100 |
| BTCUSD | 269 / 238 | 130/130 | 100/100 |

All returned bars passed OHLC and positive tick-volume checks. XAUUSD supplied the raw D1 count. Eleven old Friday buckets are expected under a retrospective application of the current UTC session hours and absent from the native feed. An exploratory one-hour seasonal adjustment matched 100/100. Keep that comparison diagnostic until the broker confirms dated historical sessions. The direct history requests returned in 0.307–0.391 seconds in this capture. That measures retrieval of existing history.

## Freshness and candle boundaries

The latest completed H4/D1 rows both matched the respective scheduled latest opens. The observed Daily open shifted across the US daylight-saving change with New York 17:00. The fixed 22:00 UTC projection matched 35 of the last 100 expected EURUSD Daily slots and 47 for BTCUSD. The optional timezone grid matched all 100 for both.

Calendar configuration accepts `alignment_timezones` for H4 and D1. `alignment_seconds` is then an offset in the configured zone's local time. The canary grid for this Spotware capture used:

```json
{
  "alignment_seconds": {"M5": 0, "H1": 0, "H4": 3600, "D1": 61200},
  "alignment_timezones": {"H4": "America/New_York", "D1": "America/New_York"}
}
```

The broker's verified open intervals are configured separately. Latest freshness means the last **expected completed candle** on that calendar. After reopening, H4/D1 context may use the latest completed candle from the preceding session. The trigger still requires its current completed bar. Both data gates remain blocked outside the market session.

| Replay of the real BTCUSD snapshot with a controlled clock | Within starting grace | 1 ms beyond grace | Expected bar returned |
| --- | --- | --- | --- |
| H4 with 15 s grace | `WAITING_FOR_CANDLE` | `MISSING_CANDLE` | `VALID` |
| D1 with 20 s grace | `WAITING_FOR_CANDLE` | `MISSING_CANDLE` | `VALID` |

The 15 s and 20 s limits are provisional demo settings. No actual H4/D1 close occurred during this capture. The controlled replay verified the waiting, blocking and recovery behavior using real candles. Clearing the latest bar's tick-volume field then produced `INVALID_MARKET_DATA` and evidence identifying the precise symbol, timeframe, candle bounds and field. The original demo tick volumes were present.

## Verification status

The timezone grid and previous-session context changes passed 129 Django tests on isolated PostgreSQL and 30 standalone quote and replay tests. Live EURUSD/XAUUSD close-to-API measurements remain open, along with intended-account verification and dated XAUUSD historical session confirmation. The untouched-evaluation archive retains its original hashes.
