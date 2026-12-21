# FQ-03 session coverage and candle delivery

The MT5 sections preserve the earlier pilot evidence and its original follow-ups. Current MVP verification uses cTrader. [Feed decision](../../decisions.md)

## Archived OANDA MT5 session coverage

The [November 26 demo export](../2026-11-26/mt5-candles-1795698594.csv) came from `OANDA_Global-Demo-1` and contains `EURUSD.sml` and `XAUUSD.sml`. For this check, use the pilot UTC+02:00 conversion within the November windows. Convert to `America/New_York` and compare bar opens with [OANDA Global Markets regular hours](https://www.oanda.com/bvi-en/cfds/hours-of-operation/). Regular FX sessions reopen at 17:05 and gold at 18:05 New York time. Both end at 16:59. Both close for the weekend after Friday's session.

To reproduce the comparison, read the CSV's `bar` rows, subtract 7,200 seconds from `server_time_s`, and use the `current` row as the exclusive cutoff. For M15, start at the first exported bar for each symbol. For H1, start 48 hours before the cutoff. On each grid, expect a bar if any minute in its interval overlaps the published regular session. Compare the set of expected opens with the set of exported `closed` opens. The [existing snapshot checker](../../../scripts/check_mt5_candles.py) independently checks prices, the latest bar and the grid, and reports raw gaps.

| MT5 symbol | Sample | Expected and present | Fully closed slots absent | Expected slots missing |
| --- | --- | ---: | ---: | ---: |
| EURUSD.sml | All 600 M15 bars | 600 | 192 | 0 |
| XAUUSD.sml | All 600 M15 bars | 600 | 216 | 0 |
| EURUSD.sml | H1, last 48 hours | 48 | 0 | 0 |
| XAUUSD.sml | H1, last 48 hours | 46 | 2 | 0 |

No opens fell in fully closed intervals in these samples. For example, the four gold M15 slots opening at 17:00, 17:15, 17:30 and 17:45 New York time on both November 24 and 25 fall within the published daily break. Partial bars overlap a session when it resumes within the interval. Full historical coverage, native H4/D1 alignment, and date-specific [holiday schedules](https://www.oanda.com/bvi-en/cfds/holiday-trading-hours/) still require verification. For a broker-confirmed calendar, capture the MT5 symbol's [quote and trading sessions](https://www.mql5.com/en/book/automation/symbols/symbols_sessions), confirm timestamp alignment, and obtain date-specific exceptions for the replay window.

## Additional close observations

Record the scheduled close and the first observation of the matching completed candle. The [November 27 MT5 watcher](../2026-11-27/mt5-mvp-live.md#1830-seoul-m15-delivery-timing) measured one uninterrupted M15 boundary at 18:30 Seoul time for both symbols at about 4.5 seconds after close. The earlier 18:15 boundary verifies recovery after restart. Further MT5 timing evidence should cover H1, H4, D1, the gold daily break, and the first completed bar after a session reopens. A historical export establishes presence at capture time. Delivery delay requires observations around the boundary.

The intended cTrader feed needs its own broker schedule. Obtain symbol-specific `schedule`, `scheduleTimeZone` and broker holiday records via [cTrader Open API symbol metadata](https://help.ctrader.com/open-api/model-messages/#protooasymbol), then verify the native candle grid and any historical exceptions. The [December 1 timing run](../2026-12-01/ctrader-demo-timing.md#candle-delivery) measured M15/H1 closes. The [December 16 evidence](../../completed-tasks.md) covers H4/D1 delivery from the development host. Deployment-host checks are tracked with FQ-07.
