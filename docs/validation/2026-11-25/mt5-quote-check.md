# FQ-01 MT5 demo quote check

## Ubuntu

1. In MT5, open the EUR/USD chart. In **Navigator → Scripts**, refresh the list and drag **CheckOandaDemoQuote** onto the chart.
2. Copy the line starting with `MT5 quote check:` from **Toolbox → Experts**. The line contains prices, the raw MT5 tick timestamp, and the UTC observation time.

The compiled script is installed under the Ubuntu MT5 installation's **MQL5 → Scripts** folder. For another installation, copy the [MQL5 source](../../../scripts/CheckOandaDemoQuote.mq5) to that installation's Scripts folder and compile it in MetaEditor (F7).

Confirm the OANDA demo server's tick time basis before calculating quote age. No freshness threshold is configured for this pilot.

## Windows Python equivalent

With MT5 Desktop running and signed in to the OANDA Global Markets demo, run these commands from the project folder in Windows PowerShell:

```powershell
py -m pip install MetaTrader5
py scripts/check_mt5_quote.py --symbol EURUSD
```

Use the exact symbol from Market Watch if it differs. The command prints bid, ask, the raw tick timestamp, and when the quote was read in UTC.

On 2026-11-25, MetaEditor compiled the Ubuntu probe with zero errors and zero warnings. The installed script matched the compiled file byte for byte. Seven synthetic checks passed on the original Python probe using a simulated MT5 connection. A separate synthetic check confirmed that the revised Python output preserves raw source time.

## Demo sample

On 2026-11-25, the user ran `CheckOandaDemoQuote` on USDCHF, M15 in Ubuntu MT5 Desktop. MT5's Experts log reported bid 0.83190 and ask 0.83203, a spread of 1.3 pips. The raw tick value was `1795615017188`. Interpreted directly as a UTC epoch, that value renders as 13:56:57.188 UTC. The probe reported an observation time of 11:56:57 UTC at whole-second precision. Treating the source value as UTC+02:00 puts it at 11:56:57.188 UTC, within the same second as the observation.

This sample establishes read-only quote access and supports UTC+02:00 for this sample. OANDA documents UTC+02:00 in standard time and UTC+03:00 in daylight time for MT5 daily candle timing. That schedule still needs verification against demo tick timestamps. This sample does not establish exact quote age or continuous collection. [OANDA Global Markets MT5 guide](https://help.oanda.com/bvi/en/faqs/mt5-user-guide-bvi.htm).

### Four consecutive captures

The user supplied four further USD/CHF captures from MT5's Experts log. The journal display was treated as UTC+09:00 because it was nine hours ahead of the probe's UTC observation in each line. The source values were converted using the UTC+02:00 offset supported by the first sample. The resulting ages are estimates at log time and may include logging delay or clock error.

| Journal time (UTC) | Tick time (UTC) | Bid | Ask | Age at log time (ms) | Tick |
| --- | --- | --- | --- | --- | --- |
| 11:58:43.508 | 11:58:42.861 | 0.83163 | 0.83175 | 647 | New |
| 11:58:44.528 | 11:58:42.861 | 0.83163 | 0.83175 | 1,667 | Repeat |
| 11:58:45.537 | 11:58:45.344 | 0.83173 | 0.83184 | 193 | New |
| 11:58:46.510 | 11:58:45.642 | 0.83173 | 0.83187 | 868 | New |

The repeated read preserved the tick's source timestamp and increased its age by 1,020 ms. The next tick reduced the age. This is a broker-demo replay case for preserving source time across polls. Four captures do not establish a freshness limit or the feed's continuous behavior.

### One-minute USD/CHF capture

[Raw demo observations](mt5-quote-capture-USDCHF-1795608237.csv) were collected by [CaptureOandaDemoQuotes](../../../scripts/CaptureOandaDemoQuotes.mq5) inside MT5 Desktop on Ubuntu. The script read the latest quote approximately every 250 ms for one minute. It recorded the source timestamp and estimated UTC at read time using a monotonic clock anchored to a UTC second boundary. The anchor was bracketed within 1,061 microseconds. This describes the precision of the anchor, with absolute clock synchronization still unverified.

| Metric | Result |
| --- | --- |
| UTC observation window | 12:03:57.000–12:04:56.821 on 2026-11-25 |
| Observations | 240 over 59.821 seconds |
| Distinct quotes | 122 |
| Repeat observations | 118 |
| Disconnected or unusable observations | 0 |
| Observed quote age with UTC+02:00 source conversion | 100 ms minimum, 405 ms median, 4,914 ms maximum |
| Negative ages | 0 |

The age estimates include time spent waiting for the next poll and any offset between the workstation and broker clocks. The sample is limited to one instrument and one short session. Seasonal conversion and production freshness limits remain open.

### Repeat USD/CHF capture

The same collector produced [240 more demo observations](mt5-quote-capture-USDCHF-1795616412.csv) over 59.859 seconds, from 14:20:12.001 to 14:21:11.860 UTC on 2026-11-25. The repeat used the same approximate 250 ms cadence and UTC+02:00 source timestamp conversion.

| Metric | First capture | Repeat capture |
| --- | ---: | ---: |
| Valid reads | 240 | 240 |
| Distinct quotes | 122 | 102 |
| Repeat observations | 118 | 138 |
| Minimum estimated age | 100 ms | −426 ms |
| Median estimated age | 405 ms | −105.5 ms |
| 95th percentile estimated age, nearest rank | 3,000 ms | 1,130 ms |
| Maximum estimated age | 4,914 ms | 2,061 ms |
| Source timestamp later than estimated observation | 0 / 240 | 137 / 240 |

Negative ages occurred in each 15-second block of the repeat. The repeat's UTC anchor bracket was 1,195 microseconds. The final file write time was within 2 ms of the final estimated read time in both runs, corroborating the collector against the Ubuntu wall clock. Neither check establishes the wall clock's absolute accuracy or verifies the broker's timestamp semantics. Resolve the apparent clock disagreement before interpreting the age distribution or selecting thresholds.
