# MT5 US500 and BTCUSD live demo check

On 2026-11-26, the OANDA demo connected and the user attached the read-only `OandaIndexCryptoFeed` publisher. This publisher uses the existing MT5 export logic scoped to US500 and BTCUSD. It compiled with zero errors or warnings. Complete snapshots were sampled at 14:18:30, 14:18:42, and 14:19:12 UTC. Both quotes moved between samples. The last file was read at 14:19:16 UTC.

## Quotes

| Market | MT5 symbol | Bid at 14:19:12 UTC | Ask | Spread | Source quote time UTC |
| --- | --- | ---: | ---: | ---: | --- |
| SPX500 | US500 | 7,230.6 | 7,231.5 | 0.9 index points | 14:19:12 |
| BTC/USD | BTCUSD | 60,708.00 | 60,751.00 | 43.00 USD per BTC | 14:19:11 |

The snapshots use the pilot server offset of UTC+02:00. Across the three samples, quote ages at observation were zero to one second for both instruments at the exporter’s whole-second precision. US500's sampled spread was 0.7–0.9 index points. BTCUSD's sampled spread was 43.00 USD per BTC.

## Completed candles and V2 bias

The existing MT5 candle checker and V2 classifier were run at the recorded snapshot time. Each series contained 600 completed bars, and all eight series matched the expected latest completed bar on the pilot grid. There were zero duplicate, out-of-order, off-grid or invalid completed bars. The table shows the nominal UTC close time and the broker's last-price candle close.

| Timeframe | Latest nominal close UTC | US500 close | US500 tick volume | US500 V2 | BTCUSD close | BTCUSD tick volume | BTCUSD V2 |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| M15 | Nov 26 14:15 | 7,233.7 | 2,197 | Sideways | 60,778.50 | 1,152 | Neutral |
| H1 | Nov 26 14:00 | 7,234.4 | 9,865 | Neutral | 60,798.50 | 4,951 | Neutral |
| H4 | Nov 26 14:00 | 7,234.4 | 34,938 | Neutral | 60,798.50 | 21,233 | Neutral |
| D1 | Nov 25 22:00 | 7,176.6 | 589,835 | Neutral | 60,169.00 | 141,962 | Bearish |

Both instruments had neutral H4 bias, so neither passed the V2 directional continuation gate at this cutoff. US500 had sideways M15 bias. The range boundaries and breakout trigger still need their own assessment.

US500's recent M15 and H1 timestamp gaps align with its scheduled daily session break. OANDA listed a Thanksgiving close for US indices at 17:59 UTC on November 26, after this observation. No BTCUSD timestamp gaps appeared in the checker's recent two-day window. Full historical session coverage, measured candle delivery delay, and disconnect/restart recovery remain open. [OANDA regular hours](https://www.oanda.com/bvi-en/cfds/hours-of-operation/) · [OANDA holiday hours](https://www.oanda.com/bvi-en/cfds/holiday-trading-hours/)
