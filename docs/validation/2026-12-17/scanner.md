# V-01–V-12 · Frozen scanner replay

The [accepted rule table](../../../MVP_SCOPE.md#approved-scanner-rules-for-replay-december-17-2026)
defines the experiments. Version `v2-frozen/2` is a sequential replay tool.
It stores pending proposals in the configured Django journal. Use an isolated
replay database. Migration `market.0004_replaysetup` adds the setup table.
It does not modify legacy proposals. The old `line` input selects historical v1.

## Replay workflow

Run `python manage.py migrate` in the replay environment. Use the
[original snapshot fields](../2026-12-16/scanner.md#input-and-decision)
for feed, symbol, calendar, clock, paired quote and candles. Replace the old
`line` object with these top-level keys. All times are UTC epoch milliseconds.
This example is the synthetic long case, with a caller-marked pullback origin.

```json
{
  "action": "freeze",
  "spec": {
    "kind": "line",
    "tf": "H1",
    "direction": "LONG",
    "start_ms": 1788184800000,
    "session": "London",
    "phase": "development",
    "plan": {"validation_ms": 1789084800000, "test_ms": 1789948800000}
  },
  "spreads": []
}
```

Use `range` with M15, H1 or H4 and omit direction for sideways cases.
Use London or New York consistently. Input history must come from one broker
environment and price side. Align to the broker calendar, including closures.
M5 needs one completed bar. Continuation needs 720 H1, 100 H4 and 100 D1.
Local ranges need 100 trigger bars. Supply 100 H4 and D1 if available.
H4 ranges need 130 H4, 100 H1 and 100 D1. Replay H4 and Daily retain provisional
H1 timing limits. Spread samples are Quote objects with source_ms, bid and ask.

1. Call `python manage.py scan_replay freeze.json` before revealing the trigger.
2. Advance by one trigger close with the same spec, new market snapshot and
   action `scan`. Call `python manage.py scan_replay next.json`. Advance once per
   completed trigger even during review. Provide action `invalidate` instead of
   scan to retire a manually invalidated structure. A consumed line requires a
   new origin. Never reuse snapshots with revised formation or baseline bars.
3. Read the proposal and immutable setup together by setup_id. An exact retry
   returns the stored result. Deduplicate downstream displays by attempt_id.
   The replay does not send notifications. Review decisions use journal WAIT,
   PASS and TAKE. A TAKE awaiting a fill remains locked. Exit quantity must
   equal entry quantity before cooldown. Only decisions known at bar open count
   toward rearming. Monitoring takes priority over expiration.
4. Keep the experiment plan fixed across all snapshots and reports. Use
   `phase` development, validation or test. Only use `reviewed: false` on
   previously unseen test cases. The software checks the supplied labels
   and chronological windows. It cannot independently prove that a human
   has never seen a chart. Freeze ownership and dataset provenance remain
   operator responsibilities.

Generate complete deterministic fixtures from the repository with

```sh
python manage.py shell -c "from market.test_replay import make, asdict, json, Path; [Path(name).write_text(json.dumps(make(n=i,kind='line'),default=asdict)) for i,name in enumerate(['freeze.json','next.json'])]"
```

## Costs and execution

The cTrader CLI manual-entry preflight additionally takes
`--spread-history quotes.json`. The file contains `symbol`, `environment`
(demo or live), `session` and `quotes` with the same Quote schema. Use matched
broker quotes. Each earlier day contributes its first positive spread in the
same local minute. Missing history, excess spread or manual review returns
nonzero. Check `preflight_passed` separately from market-data `status`.
Even a pass grants no order authorization.

Run `python manage.py replay_analysis resolve exits.json` with a JSON object
containing entry, stop and contiguous post-entry bars. For sideways use
`partial: true`. For continuation pass the frozen target price. Omission of
target in single-exit mode models the 1R comparison. Each bar has start, end
(exclusive), low, high and optionally complete_ticks with ticks as ordered
[timestamp, price] pairs or children with the same bar format. Include all
post-entry data required to resolve the outcome. Use execution-side prices.
The resolver assumes fills at the supplied levels. Account separately for
costs and slippage. It never writes fills or replaces the journal.

Run `python manage.py replay_analysis report results.json` with plan and records.
Each record has id, start_ms, end_ms, setup (line or range), symbol, tf,
session, status (resolved, unresolved, ambiguous or missed), reviewed and,
for lines, rvol. For resolved and missed cases provide gross_r and cost_r.
Include a Boolean false_break label on resolved cases. Use unique case IDs,
one rule version per report, and predeclare the labeling criteria. The two
RVOL groups overlap by design. Compare their net outcomes separately.
Unresolved and ambiguous cases are excluded from net metrics. A missing
profit factor indicates no observed loss. Results depend on supplied labels.

## Conflict and regression checks

| Risk | Resolution |
| --- | --- |
| Repainting or duplicate proposals | Persist the freeze before scanning, reject revised input, lock state during processing and use stable attempt keys. One active range per feed, symbol and formation timeframe. |
| Context veto on local ranges | Missing H4/D1 is visible. H4 ranges use pre-range structure and current Daily alignment. Continuation still requires both series. |
| Older quote-only preflight | Feed status is separate from combined preflight. The CLI now requires matched spread history for success. |
| Unapproved execution | Pending proposals only. No broker orders. Execution resolution runs separately from candidate generation. |
| Replay accidentally treated as live | The stream collector and legacy scanner retain their prior modes. No scheduled scanning or live threshold tuning. |

December 17, 2026. Synthetic tests using isolated SQLite settings passed
87 Django tests, including 20 new replay tests, and 19 separate quote tests
(`python manage.py test` and `python -m unittest scripts.test_quote_freshness`).
Django system and migration checks passed. A file-backed SQLite migration
followed by separate freeze, scan and repeat processes retained one setup and
one pending proposal with an identical attempt ID on both scans.
No deployment database upgrade, live session validation, PostgreSQL concurrency
test, or held-out accuracy estimate was performed.
