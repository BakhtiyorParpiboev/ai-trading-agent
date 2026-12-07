# USD/CAD M5 V2 bias check

**Result:** Bearish, trending regime with potential trend strength at the 2026-11-26 14:20 UTC candle close. Latest completed close was 1.42200.

Requested 300 five-minute OHLCV bars for `OANDA:USDCAD` through TradingView. Excluded the forming 14:20 UTC bar and ran the project’s `MarketBiasV2().classify` with default settings on the remaining 299 completed bars. Opening timestamps were strictly increasing and on the five-minute grid, with no gaps in the latest 55 completed bars.

| V2 check | Reading | Bearish threshold |
| --- | ---: | --- |
| 20-bar signed efficiency | −0.3224 | Below −0.30 |
| 50-bar signed efficiency | −0.1167 | Below −0.10 |
| ADX 14 | 20.86 | Above 20 |
| Close and EMA 50 | 1.42200 below 1.42301 | Close below a falling EMA |

This TradingView snapshot is a bias diagnostic. The strategy uses H4 for its primary directional bias and M15 as the minimum entry timeframe. [MVP scope](../../../MVP_SCOPE.md)
