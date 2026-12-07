# Deterministic market-data validation

## Architecture

The project has a read-only Node cTrader feed, a separate MT5 pilot,
Python bias and trendline diagnostics, a CSV backfill and replay path,
and a Django journal for human proposals, decisions, and fills. The
reviewed strategy requires manual order placement. The repo has no live
strategy orchestrator, LLM scanner, order sender, or executable risk
and position-management engine.

The new cTrader diagnostics request broker history and same-event
bid/ask quotes over the existing read-only connection. The Python gate
checks the host clock, broker-session coverage, the expected closed
candle, required candle history, and quote timestamps. Valid diagnostics
claim the series and candle open in a local SQLite file before calling
the existing V2 classifier. The quote-only entry preflight rereads the
latest pair and applies the stricter execution limit. It also checks
that the reviewed candle is still the latest expected closed candle.
The result is market-data eligibility for a manual entry. Human approval,
risk, news and all other strategy rules still apply. M5 is supported
for data validation and diagnostics. The approved entry timeframes
remain as specified in the strategy scope.

The original cTrader snapshot, MT5 reader, offline tools, and journal
remain available through their existing entry points.

## Configuration

Expected candle selection is the latest closed candle on the verified
broker grid. The exact grace, maximum quote age, and future-tolerance
boundaries are inclusive.

| Starting value | M5 | M15 | H1 |
| --- | ---: | ---: | ---: |
| Candle arrival grace | 10 s | 15 s | 30 s |
| Maximum scan quote age | 5 s | 10 s | 15 s |
| Maximum manual-entry quote age | 3 s | 3 s | 3 s |
| Future timestamp and absolute collector offset tolerance | 1 s | 1 s | 1 s |
| Retry interval | 2 s | 3 s | 5 s |
| Missing candles allowed in older required history | 0 | 0 | 0 |
| Missing latest candle allowed | 0 | 0 | 0 |

Supply an environment-bound JSON calendar with absolute timestamps from
the broker schedule. Expand weekly sessions, holidays, early closes,
and breaks into verified open intervals. An empty span **inside**
verified coverage means the market is closed. Expired or unavailable
coverage blocks the affected series. Match exact broker symbol names.
Alignment offsets are seconds from the Unix-epoch timeframe grid. Use
zero only if verified for the symbol and interval. The Linux command
reads synchronization status and offset from systemd-timesyncd. Other
time services require a trusted clock adapter.

This example shows the file format for one symbol and a limited
coverage window. Use broker-verified times and sufficient coverage for
the selected history lookback when running diagnostics.

```json
{
  "environment": "demo",
  "symbols": {
    "EURUSD": {
      "verified_from": "2026-12-01T00:00:00Z",
      "verified_until": "2026-12-02T00:00:00Z",
      "alignment_seconds": {"M5": 0, "M15": 0, "H1": 0},
      "sessions": [
        {"open": "2026-12-01T00:00:00Z", "close": "2026-12-01T21:55:00Z", "name": "regular"}
      ]
    }
  },
  "overrides": []
}
```

Override rules take a `settings` object and optional `symbol`,
`timeframe` and `session` selectors. Supported keys are
`candle_grace_s`, `scan_quote_age_s`, `execution_quote_age_s`,
`future_tolerance_s`, `retry_s`, and `missing_history_tolerance`.
More specific matches apply last. File order breaks ties. Changes are
operator-controlled and require explicit approval. The latest candle
remains mandatory regardless of the history tolerance.

## Retry, audit, and recovery

- At reopening, wait for the first newly closed candle in that session.
  A request sent before that candle's close cannot establish completion.
- Missing latest candles wait through the configured grace. The scan
  remains blocked beyond grace until the exact expected candle and all
  other required inputs pass. An observation after grace is counted.
- cTrader omits bars for intervals without ticks. A missing in-session
  candle blocks the scan at the default tolerance because the available
  inputs cannot establish whether the missing bar reflects a quiet
  interval or a data gap. The gate preserves session gaps and never
  interpolates candles. [cTrader trendbar availability](https://help.ctrader.com/open-api/faq/#if-there-were-no-incoming-ticks-will-the-ctrader-backend-still-return-trend-bars-for-the-period)
- A disconnect invalidates the affected inputs. The next poll reconnects
  and rechecks the requested windows. Identical duplicate candles count
  once. Conflicting duplicates block their series.
- JSON records include status, expected and actual opens, expected
  close, quote age, clock offset, thresholds, reason, retry count and
  recovery time. Repeated states are suppressed. The watch command
  reports counts and per-series timing maxima when stopped with Ctrl+C.
  Observed delay measures receipt following the scheduled close and
  includes polling and the network. A late startup can inflate it.
- The local ledger guarantees at-most-once diagnostic invocation
  for a claimed candle within the same state file. If a process
  stops after claiming but before finishing analysis, the claim remains
  and that candle is skipped on restart. An eventual order sender will
  need its own broker-aware idempotency and the existing approval and
  risk gates.

## Verification

```sh
python manage.py test market scripts.test_quote_freshness -v 1
```

All **77 tests** passed against an isolated PostgreSQL 16 database.
The Node transport tests used a mocked cTrader peer. They verified
canonical M5 candles and paired quotes, plus the original snapshot
formats and default timeframes. Controlled-clock tests covered exact
grace and quote-age boundaries, a still-forming candle, quote expiry
during analysis, timestamp and clock rejection, scheduled closures,
shortened sessions, historical gaps, concurrent timeframes, reconnect
recovery, and deduplication after restart. A regression test compared
gated V2 results with the existing classifier. The journal regression
covered manual decisions, frozen risk and exit levels, and linked
entry and partial-exit fills while new-entry preflight was blocked.

The new gate still needs validation against the intended broker
calendar and deployment host. H4 and Daily remain available in the
original snapshot. Their session alignment and operational thresholds
are outside the M5/M15/H1 gate. Existing strategy code and trading
rules were verified unchanged.
