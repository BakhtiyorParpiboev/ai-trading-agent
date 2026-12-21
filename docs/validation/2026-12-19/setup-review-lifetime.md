# FQ-V2-06 · Wait and next-close verification

The live watcher and development replay record the next expected close on the trigger timeframe as the review deadline. The local inbox uses the same value. A review marked Wait is parked until the deadline, and the candidate-based manual-entry preflight blocks entry. The review display becomes expired at the deadline even if the notification worker is offline. On recovery the worker publishes one final expiration notice and cancels missed active notices.

The next candle can open a new case if it qualifies under the applicable setup rules. Sideways attempts retain the V-07 requirement for two inside closes to rearm the frozen range. A confirmed, already filled position continues its monitoring workflow after the signal deadline. The archived holdout continues to use its original source and rules.

## Local commands

```sh
python manage.py record_setup_review PROPOSAL_UUID wait --reason "Check the next close"
python manage.py show_setup_review PROPOSAL_UUID
python manage.py publish_setup_notifications --watch
python manage.py setup_entry_preflight PROPOSAL_UUID --calendar broker-calendar.json --spread-history spread-history.json
```

Use the signal UUID in `setup_entry_preflight` to apply the journaled review and expiry checks as well as the current quote and spread checks. The candidate must have a recorded Confirm before a market preflight can pass. A live entry preflight also needs a verified news snapshot and its age limit. The command checks the deadline again after reading the quote. The existing standalone market-data command remains available for diagnostics.

## Test evidence

All 122 tests passed on an isolated UTF-8 PostgreSQL instance. The 30 standalone quote and replay tests also passed. Controlled-clock tests cover M5, M15 and H1 at the exact deadline, a late candle with the notification worker stopped, one final notice after recovery, an H4 range with an H1 trigger, and network I/O crossing expiry. Live order placement and external notification delivery were outside these tests.
