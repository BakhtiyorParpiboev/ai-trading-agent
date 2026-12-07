# cTrader demo feed timing

## Scope

The workspace connected directly to the cTrader Open API demo endpoint using
read-only account authorization. The measurement used EUR/USD and XAU/USD.
Seoul time is UTC+09:00. All elapsed times use the collector's UTC timestamps.

## Collector clock

At 15:47 Seoul, three NTP probes each to Cloudflare, Google, NIST, and
South Korea's KRISS returned 12 valid replies. An offset above zero means
the collector clock read ahead of the reference.

| Measure | Result |
| --- | ---: |
| Median collector offset across all 12 replies | −0.069 ms |
| Minimum and maximum collector offset | −23.059 to +10.307 ms |
| Collector offset on the fastest reply from each reference | +3.477 to +9.188 ms |
| Fastest KRISS reply | +9.188 ms offset, 30.212 ms round trip |
| Median round trip across all 12 replies | 80.962 ms |

The system time daemon also reported an active Ubuntu NTP peer with a
15.107 ms offset estimate and 269.347 ms round trip. Network asymmetry
limits the accuracy of individual estimates. The measurements are a
point-in-time check of the capture host.
[NTP offset and round-trip method](https://datatracker.ietf.org/doc/html/rfc5905)

## Candle delivery

The probe requested recent bars over a single authenticated connection
starting at each scheduled boundary. It matched the exact expected candle
open and checked positive prices, OHLC consistency, tick volume, and
duplicate timestamps for the expected row. The elapsed value begins at
the scheduled close and ends when the first matching historical response
is received. It includes request scheduling and network transit.
Stream events carrying bar data before the scheduled close were excluded
from completed-bar timing.

| Seoul close | Timeframe | EUR/USD | XAU/USD |
| --- | --- | ---: | ---: |
| 15:49 | M1 | 3,350 ms | 921 ms |
| 15:50 | M1 | 2,026 ms | 986 ms |
| 15:51 | M1 | 1,685 ms | 1,118 ms |
| 16:00 | M15 | 344 ms | 965 ms |
| 16:00 | H1 | 1,661 ms | 2,301 ms |

All 10 expected rows passed. At 16:00 Seoul, every M15 and H1 request
returned the target bar on the first poll. The four requests started
0, 595, 1,215, and 1,911 ms after the boundary in table order, EUR/USD
then XAU/USD within each timeframe. Request round trips were 344–446 ms.
The received times give upper bounds for when the bars were available
through the API. Poll order limits comparisons between instruments and
timeframes. The stream carried previews for both symbols at the 16:00
boundary. The historical responses supplied all measured close evidence.

## Quote freshness

The stream ran from 15:48:39 to 16:00:30 Seoul. Age is collector receipt
time minus the source timestamp. The table covers subsequent spot events
with at least one positive price and increasing source timestamps, after
excluding the initial event for each symbol. Percentiles use nearest rank.

| Instrument | Events | Median age | P95 age | P99 age | Max age | P95 gap between updates | Max gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EUR/USD | 349 | 199 ms | 449 ms | 542 ms | 673 ms | 6.689 s | 24.703 s |
| XAU/USD | 1,747 | 213 ms | 445 ms | 538 ms | 749 ms | 0.903 s | 3.632 s |

For same-event bid/ask pairs, the P99 receipt age was 542 ms for EUR/USD
(292 pairs) and 537 ms for XAU/USD (1,706 pairs). The capture observed
zero future-dated advancing quote events, missing spot timestamps, or
crossed bid/ask pairs. The update gaps show how long the cached price can
age between events. EUR/USD went 24.703 seconds between updates even
though its quotes arrived within 673 ms of their source timestamps.

## Evidence limits

The sample covers one M15 and one H1 boundary, three M1 boundaries, and
about 12 minutes of quotes. H4 and Daily rollover, session coverage,
reconnect behavior, and the timing from the intended deployment server
remain unverified. Candle delivery grace, maximum quote age, and
future-clock tolerance are pending decisions.
