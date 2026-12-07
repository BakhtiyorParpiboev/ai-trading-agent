# Forex MVP feed evaluation and decision

**Decision date** 23 November 2026, Seoul time

## Selected feed and fallback

- **Historical research baseline** — HistData Generic ASCII M1 bid for EUR/USD and XAU/USD. The existing review used 2019 for warmup and 2020–2025 for evaluation. Use this baseline for comparing price structure. The archive’s terms for automated use, retention, and redistribution could not be verified. New automated use of its files depends on confirming the applicable rights. Keep raw archives and derived candles out of shared deliverables while those rights are unresolved. [Original source decision][case-review] · [HistData format FAQ][hd-faq]
- **Designated offline replay** — Run `scripts/validate_history.py` against a versioned local pack of permitted EUR/USD 1H, 4H, and Daily OHLC CSVs when a connection is down, intraday history is missing, or the feed cannot be used for automation. Use synthetic CSVs for development and test runs when no permitted market-data pack is available. Historical validity claims require a permitted real-data pack. The current runner covers bias and anchor diagnostics. [Existing replay evidence][validation]
- **Recent data candidate** — Direct OANDA v20 practice API is the preferred candidate for a read-only pilot because the API documents recent and historical candles with separate bid and ask components. Activation depends on account eligibility, the account entity’s API agreement, and a sample coverage and alignment check. No recent feed has been activated by this decision. Keep the workflow in offline replay until those checks pass. [OANDA API introduction][o-intro] · [Candles endpoint][o-pricing]
- **Manual chart reference** — Use TradingView for human chart inspection and Bar Replay under its terms. The existing connector observations and export results remain historical evidence. TradingView’s standard terms restrict non-display use, so its market data is excluded from the automated feed and fallback. [TradingView terms][tv-terms] · [Bar Replay availability][tv-replay]

## Candidate comparison

| Candidate | Historical and recent coverage | Bid and ask | Timestamp semantics | Rate and retrieval limits | Terms and licensing |
| --- | --- | --- | --- | --- | --- |
| **HistData Generic ASCII archive** | The project used M1 data for EUR/USD and XAU/USD covering 2019 warmup and 2020–2025 evaluation. M1 was aggregated into 1H, 4H, and Daily, and into 15M for a later case. HistData offers archive updates. The latest available file and delivery delay for each instrument were unverified. | The selected M1 format contains bid OHLC. Generic ASCII tick is a separate format that includes bid and ask. The review did not validate tick coverage, spread, or usable volume. | Source clock is fixed EST (UTC−05:00), year-round. UTC conversion and the 4H or Daily aggregation boundary are separate choices. | File downloads through the website or FTP/SFTP. No numeric request rate or concurrency limit was verified in the published material reviewed. Offline playback has no provider request quota. | Free archive access is documented. Permission for the intended automated processing, retention, and sharing was not verified. [Project review][case-review] · [HistData FAQ][hd-faq] · [FTP/SFTP][hd-ftp] · [Updates][hd-updates] |
| **TradingView charts and previously tested connection** | Recent chart bars were available. The connection returned about 5,000 1H bars per requested spot feed, with that sample starting in January 2026. The project found no 2021 1H window for FXCM or OANDA and no 2024 15M window for FXCM, OANDA, or FOREX.COM through that connection. Bar Replay has separate plan-, symbol-, and interval-dependent depth. | Prior exports used chart OHLC with price basis unverified. TradingView documents midpoint candles for OANDA charts. Historical paired bid/ask bars were unverified for the three chart feeds. | The project’s numeric CSV `time` values represent bar opens in Unix seconds. Provider sessions determine candle boundaries, and the chart display timezone can differ. Prior validation used nominal durations for closes. | Chart intraday history has a plan-dependent limit of 5,000 to 40,000 bars. The observed connector response was a bar count, so its request throughput remains unknown. TradingView provides no public data API for this use. | Published terms restrict market data to display use and prohibit non-display processing under the standard license. Use of chart exports for automated analysis requires separate authorization. [Project validation][validation] · [Connector gaps][case-check] · [Chart limits][tv-limits] · [Replay][tv-replay] · [Midpoint charts][tv-mid] · [Time semantics][tv-time] · [API availability][tv-api] · [CSV export][tv-export] · [Terms][tv-terms] |
| **OANDA v20 direct API** | Documents recent prices and historical pricing back to 2005. The earliest and latest retrievable bars for EUR/USD and XAU/USD at M15, H1, H4, and D depend on the actual account and instrument and remain unverified here. | Candle requests support midpoint, bid, and ask components. The candle response also exposes a completion flag. Side-specific bars can support spread-aware analysis, while OHLC alone leaves intrabar event order unresolved. | Returns UTC start times for candles. Defaults align applicable periods to 17:00 America/New_York, with daylight-saving changes in the UTC boundary. | Development guide lists 120 REST requests/sec per IP, 20 active streams per IP, and 2 new connections/sec. The candle endpoint lists up to 5,000 bars in the `count` parameter. Best practices recommend at most 100 requests/sec on an established connection. The separate comparison table lists a polling figure of 30 without a unit, so confirm the applicable polling limit before sustained collection. | Requires an eligible v20 account and agreement to its API license. The U.S. agreement limits use to internal purposes and restricts redistribution and retransmission. Verify the terms of the actual account entity and intended deployment before adoption. [Introduction][o-intro] · [Candle schema][o-candles] · [Pricing endpoint][o-pricing] · [Development guide][o-limits] · [Best practices][o-best] · [API comparison][o-compare] · [U.S. API agreement][o-license] |

## Offline replay procedure

1. Keep a separate set of files per instrument and provider. Record the provider symbol, price side, date range per interval, file hash, allowed usage, aggregation boundary and timezone, and replay cutoff. Preserve gaps and reject duplicate, out-of-order, or incomplete candles. Avoid combining providers mid-series. Compare different feeds as separate runs because feed changes can move anchors, closes, and classifications. [Cross-feed examples][case-check]
2. Convert HistData’s fixed UTC−05:00 timestamps to UTC before aggregation. For example, a raw July timestamp of 12:00 becomes 17:00 UTC. A separate 17:00 New York session boundary, where appropriate, falls at 21:00 UTC in summer and 22:00 UTC in winter. Use the session convention recorded for the pack. When the actual close of a holiday or shortened-session candle cannot be represented by the runner’s nominal duration, exclude that candle from timed validation and record the gap. [HistData FAQ][hd-faq] · [OANDA alignment][o-pricing] · [Existing validation limits][validation]
3. For the current EUR/USD runner, supply three CSVs with the columns `time,open,high,low,close` and integer UTC Unix seconds for bar opens. The runner uses the supplied `--as-of` and nominal 1H, 4H, and 24H durations, without changing the input session boundaries. It records file hashes and timestamp audits. Keep the 15M and XAU/USD workflows separate because the runner currently fixes these inputs to EUR/USD 1H, 4H, and Daily.

   ```sh
   python scripts/validate_history.py \
     --h1 /path/to/permitted/eurusd-1h.csv \
     --h4 /path/to/permitted/eurusd-4h.csv \
     --daily /path/to/permitted/eurusd-1d.csv \
     --as-of 2026-11-16T00:00:00+00:00 \
     --output /tmp/forex-replay.json
   ```

4. Treat bid-only runs as price-structure evidence. Leave spread, executable fills, and volume-dependent eligibility unverified when the required data is absent. For the recent-data pilot, check overlapping samples at all four intervals for each available instrument, measure lag and gaps, check a daylight-saving rollover and a shortened session, and confirm bid/ask, volume type, and completed-candle behavior. Page and cache successful history requests within the applicable terms. Reuse connections and back off on HTTP 429. [OANDA development guide][o-limits] · [Existing volume evidence][case-check]

[case-review]: ../validation/2026-11-20/v2-case-review.md#source-decision
[case-check]: ../validation/2026-11-21/day5-tradingview-case-check.md
[validation]: ../validation/2026-11-16/report.md
[hd-faq]: https://ftpsite.histdata.com/f-a-q/
[hd-ftp]: https://www.histdata.com/download-by-ftp/
[hd-updates]: https://www.histdata.com/automatic-updates-forex-historical-data/
[tv-limits]: https://www.tradingview.com/support/solutions/43000480679-historical-intraday-data-bars-and-limits-explained/
[tv-replay]: https://www.tradingview.com/support/solutions/43000692816-how-much-data-is-available-for-bar-replay/
[tv-mid]: https://www.tradingview.com/support/solutions/43000612408-why-was-my-order-executed-not-executed-although-the-price-on-the-chart-reached-or-didn-t-reach-the-order-level/
[tv-time]: https://www.tradingview.com/pine-script-docs/concepts/time/
[tv-api]: https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/
[tv-export]: https://www.tradingview.com/support/solutions/43000537255-how-to-export-chart-data/
[tv-terms]: https://www.tradingview.com/policies/
[o-intro]: https://developer.oanda.com/rest-live-v20/introduction/
[o-candles]: https://developer.oanda.com/rest-live-v20/instrument-df/
[o-pricing]: https://developer.oanda.com/rest-live-v20/pricing-ep/
[o-limits]: https://developer.oanda.com/rest-live-v20/development-guide/
[o-best]: https://developer.oanda.com/rest-live-v20/best-practices/
[o-compare]: https://developer.oanda.com/rest-live-v20/api-comparison/
[o-license]: https://legal.oanda.com/oc/api_license_agreement_oc/en
