# BTCUSD cTrader demo candle-close check

December 19, 2026 at 14:30 Seoul (05:30 UTC). [Raw timing and diagnostic evidence](btc-demo-candle-close.json)

The live endpoint authenticated the application, but the available token did not authorize the selected live account. Spotware demo listed BTCUSD with a session covering the test and returned multiple changing paired quotes with ages of 317–798 ms. The broker schedule uses Europe/Bucharest and the scheduled Saturday close was 06:59:55 Seoul on December 20. [cTrader schedule semantics](https://help.ctrader.com/open-api/model-messages/#protooainterval)

Two read-only cTrader connections and two instances of the existing bias diagnostic gate watched the same market boundary. The collector was synchronized and reported an 18.671 ms offset. Each diagnostic used 100 completed candles, validated the exact expected open, and checked OHLC, tick volume, missing bars and quote age. Historical requests started before and after the boundary. The table uses the first matching response received after close.

| BTCUSD interval (Seoul) | First received after close | First valid gate evaluation | Previous first-notification budget | Estimated first notification with the previous 5 s processing and delivery allowance |
| --- | ---: | ---: | ---: | ---: |
| M5 · 14:25–14:30 | 0.792 s | +0.793 s | 20 s | ≈5.8 s |
| M15 · 14:15–14:30 | 1.777 s | +1.779 s | 25 s | ≈6.8 s |

The first valid poll evaluated one target candle per timeframe. Repeated polling and reopening each local SQLite claim ledger left the analysis count at one. Notification delivery was outside the measured path. These are two observations from one session. The M5/M15 BTCUSD diagnostic does not exercise the separate EURUSD/XAUUSD H1 candidate watcher.
