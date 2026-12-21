# H1 historical replay

Run from the project root against a migrated Django database.

```sh
.venv/bin/python manage.py replay_h1 scripts/test_fixtures/h1/BTCUSD.json
.venv/bin/python manage.py replay_h1 scripts/test_fixtures/h1/SPX500.json
```

Both fixtures are synthetic. The input covers three hourly decisions on
2026-09-01 at 00:00, 01:00 and 02:00 UTC plus warm-up bars. Expect a freeze
at 00:00 and exactly one candidate at 01:00, LONG for BTCUSD and SHORT for
SPX500. These cases verify scanner behavior only.

## Input contract

Use one symbol per JSON file. Supply symbol, feed, session, H4/D1 context_limits
and a broker calendar known before the run. Calendar sessions and alignment
follow market.data_validation.Calendar. All *_ms fields are UTC epoch
milliseconds. start_ms and end_ms include both boundary closes.

Include M5, H1, H4 and D1 candle arrays with OHLC, tick_volume, open_ms,
requested_ms and received_ms. Supply at least 1, 720, 100 and 100 completed
bars respectively before the first decision, including the decision bar.
Quote records require bid, ask, source_ms and received_ms. Use actual receipt
times when available. A later historical download cannot establish earlier
availability. The example fixtures simulate delivery at close.

The replay uses the exact H1 close as cutoff. A candle must have closed by
request time and arrived by cutoff. A late observation can enter later
history but cannot trigger a retroactive decision. Missing observations,
conflicting bars and closed markets retain the scanner's validation behavior.
This does not simulate five-minute polling retries. News stays unknown.

## Output and verification

The JSON timeline lists scanner states in time order. Candidates include
the freeze and signal times, latest receipt per timeframe, quote receipt
and a digest of stored evidence. A dedicated feed namespace and transaction
rollback isolate demo data. No broker or Telegram requests are made.

On 2026-12-19 two runs per fixture on PostgreSQL produced byte-identical
output per symbol. Setup, proposal and notification row counts were unchanged.
Run the regression suite with `python manage.py test market.test_historical_replay`.
