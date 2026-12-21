# TS-01 · H1 continuation replay

Run `python manage.py scan_replay snapshot.json` against a migrated **replay database**.
The command writes pending proposals to the configured Django journal. It never
sends notifications, approves risk or places orders. The rule evaluates the
latest completed H1 candle only. Advance the replay one H1 close at a time.

To generate a synthetic example from the test fixture in a development shell, run

```sh
python manage.py shell -c "from market.test_scanner import snapshot; from dataclasses import asdict; import json; from pathlib import Path; Path('example-ts01.json').write_text(json.dumps(snapshot(), default=asdict))"
python manage.py scan_replay example-ts01.json
python manage.py scan_replay example-ts01.json
```

The first invocation on a clean journal prints `created`. The second prints
`existing` with the same UUID. Use `snapshot(short=True)` for the mirrored case.

## Input and decision

Use a single provider, environment, symbol and price side per JSON document.
The caller supplies that provenance and the preselected pullback origin.
All timestamps use UTC epoch milliseconds.

| Key | Required contents |
| --- | --- |
| symbol, feed | EURUSD or XAUUSD and a stable feed identifier including environment and price side |
| clock, quote | now_ms, synchronized, offset_ms and a paired quote with source_ms, bid, ask |
| calendar | verified_from_ms, verified_until_ms, sessions with open_ms, close_ms, name, and alignment_seconds keyed by timeframe |
| candles | M5, H1, H4, D1 arrays of open_ms, open, high, low, close, tick_volume, requested_ms, received_ms. Supply one completed M5 and 100 completed bars for each other series. |
| line | direction LONG or SHORT, first_ms and second_ms identifying H1 opens, frozen_ms, half_width in symbol price units, volume_window, volume_multiple and optional pivot_bars (default 2 per side) |

The provisional replay convention for `v2-h1-line-zone/1` uses unique wick
pivots confirmed by the freeze, which must be no later than trigger open.
Project by trading-bar index. Compare both open and close to the zone at the
trigger index. The body must start at or outside the near edge and finish
strictly beyond the far edge. Any earlier close beyond the projected far edge
after the first anchor invalidates this line. Equality passes the directional
wick limit. Compare tick count to the specified multiple of the preceding
window mean, excluding the trigger. The synthetic 1.5× over 20 bars is a test
case only. H4 V2 must agree. Opposing D1 V2 blocks as a provisional proxy for
clear Daily conflict. Human review still covers Daily structure, channel health,
origin, liquidity, news, risk and paths.

M5 is a freshness check only. The replay uses H1 timing limits for H4/D1
pending calibration. A stale quote remains flagged for review. The original
quote preflight remains mandatory for entry. The existing live diagnostic
timeframe choices are unchanged. The primary key combines replay mode, feed,
symbol, rule version, close and direction. A second qualifying run with changed
parameters or revised strategy candles raises a conflict and retains the first record.

## Strategy weaknesses to resolve

| Setup | Failure mode | Next check |
| --- | --- | --- |
| Continuation | Selecting a favorable origin after seeing the break introduces hindsight. An asserted freeze timestamp alone cannot prove selection time. | Capture the reviewed line before reveal. Replay alternate origins and widths on development data only. |
| Continuation | A rolling activity mean mixes quiet hours with session opens. A tick spike can pass without establishing liquidity. | Compare same-session baselines and review spread independently. |
| Sideways | Redrawing a range around the trigger or repeatedly counting the same excursion inflates signals. | Define minimum touches, range expiry and re-entry before rearming. Freeze both edges before the trigger. |
| Sideways | Using the consolidating H4 bars to infer the approach trend can erase it. Applying the same veto to H1/M15 contradicts scope. | Save pre-range H4 trend and Daily alignment for H4 ranges only. Treat higher frames as context on H1/M15. |
| Sideways | One OHLC bar can hit a partial target and stop in unknown order. | Use finer evidence or mark ambiguous. Preserve the original stop and both target levels. |

## Verification

On December 16, 2026, `python manage.py test market` with an isolated SQLite
settings override passed 67 tests, including nine scanner tests.
`python -m unittest scripts.test_quote_freshness` passed 19 tests.
Synthetic tests cover both directions, strict edges, gaps, wick equality,
volume, context, missing and forming bars, cutoff, pivot confirmation, duplicate
runs and evidence conflicts. No live scanner, PostgreSQL concurrency, profitability
or held-out performance claim follows from these tests.
