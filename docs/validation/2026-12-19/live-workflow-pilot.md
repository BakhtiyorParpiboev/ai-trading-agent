# Predeployment live workflow pilot

Verified December 19, 2026. [Structured evidence](live-workflow-pilot.json)

| Work | Development result |
| --- | --- |
| FQ-V2-08 · Higher-timeframe volume | The H1 candidate watcher reports feed, symbol, H4 or D1, affected completed candle boundaries in UTC, and missing or invalid `tick_volume`. Required evidence failures block the candidate. A missing candle is reported as incomplete history. Local sideways replay keeps optional-context gaps on the candidate. Spotware demo returned five H4 and five D1 bars for each of EURUSD and XAUUSD, all with positive tick counts. Null H4 and zero D1 were simulated. |
| FQ-V2-09 · Position monitoring | The monitor observes frozen SL/TP1/TP2 against bid for longs and ask for shorts. Actual manual fills and remaining quantity are shown separately from observed touches. Stale or unavailable quotes and an expired worker heartbeat call for human monitoring. After an outage, deliberate resume follows reconciliation of manual fills. |
| Macro-news | The quote preflight and watcher read versioned publisher snapshots. A listed event blocks applicable instruments for the four hours before release. Eight-hour coverage, stale inputs, unresolved timestamps and publisher checks can yield `NEWS UNKNOWN`. Multiple events and schedule revisions retain their own evidence. |
| Automated scanner | `watch_candidates` freezes one operator-selected H1 continuation setup and watches for completed cTrader candles. It returns a versioned technical candidate pending evaluation and never places an order. Required H4/D1 limits and the calendar are explicit configuration. The test includes first-break handling after a missed boundary and stale-quote visualization for a valid candidate. |
| Candidate deduplication | Database identity includes feed, symbol, rule version, direction, trigger timeframe and candle close. A repeat or competing freeze does not overwrite the first evidence. A PostgreSQL test ran two concurrent configurations on the same close and stored one proposal. |

## Try the commands

Run migrations against a disposable development database. Use the existing [verified calendar format](../2026-12-01/deterministic-market-validation.md#configuration), with M5, H1, H4 and D1 alignment. The scanner setup JSON takes:

- `symbol`, `feed_id`, `direction` (LONG/SHORT), `session` (London/New York), and `origin_utc` (the reviewer-selected pullback origin).
- `context_limits` with H4 and D1 entries using the `Thresholds` field names in the collector configuration. Set these for the selected account. The tests reuse the provisional H1 limits.

```sh
python manage.py watch_candidates --setup setup.json --calendar broker-calendar.json --freeze
python manage.py watch_candidates --setup setup.json --calendar broker-calendar.json
python manage.py monitor_position DECISION_UUID --calendar broker-calendar.json --feed-id demo-account --max-quote-age-s 5 --heartbeat-timeout-s 10 --watch
python manage.py monitor_position DECISION_UUID --heartbeat-timeout-s 10 --status
```

Use the same `feed_id` for the scanner setup and position monitor. Commands use demo unless `--live` is supplied. The numbers in the monitoring commands illustrate configurable timing. The monitor watches a journaled TAKE with actual entry fills and freezes the recorded levels on its first observation. After reconciling the journal on a handoff, use `--resume` with the same calendar, feed and timing arguments before restarting `--watch`. The watcher handles a single frozen setup per invocation and exits after its first candidate or when the formation is no longer usable. Market state, candidate output and handoff status are available as JSON. External delivery still requires a notifier.

On both `watch_candidates` and `scripts.validate_ctrader_feed`, pass `--news-calendar publisher.json --news-max-age-s SECONDS` to check a calendar. A publisher snapshot has `version`, `verified_at` in UTC, `coverage` keyed by event kind with `source`, `from`, and `until`, and `events` records with `id`, `kind`, `source`, `scheduled_at`, and optional `status` (scheduled or cancelled). Use the same event ID when the publisher moves a release and change the snapshot version. Review the publishing agency before claiming coverage. Automatic source ingestion, the production freshness threshold and the definition of a major Fed Chair speech remain open. The live quote preflight requires clear news in addition to existing market checks.

The publisher-reference simulation applied the four-hour rule to the Fed's official December 30 minutes entry. As a second source check, the BLS lists December CPI on January 13 at 08:30 Eastern. These checks establish example publisher timestamps. They do not constitute a complete calendar or an observed trade. [Fed calendar](https://www.federalreserve.gov/newsevents/2026-december.htm) · [BLS schedule](https://www.bls.gov/schedule/2027/home.htm)

## Verification

- Isolated PostgreSQL ran all 98 Django tests, including the concurrent live candidate test and the existing replay concurrency test. The 30 standalone quote and replay tests also passed.
- The Spotware demo validation stream returned all four H4/D1 history responses. The markets were closed during this check. No real-time trigger or open-position monitoring was exercised against the broker.
- Each original checksum matches the frozen holdout archive. The working tree now includes a monitoring model and replay diagnostics for missing volume. Use the archive for the untouched backtest and keep this watcher out of that evaluation dataset.
