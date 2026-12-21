# Spotware demo H1 setups · 2026-12-19 13:48 UTC

These are provisional inputs for human review. Neither setup has been frozen.
The two latest intact SHORT lines found by the project line_zone rule use
confirmed H1 lows. BTCUSD anchors were Dec 16 18:00 and Dec 18 13:00 UTC.
SPX500 anchors were Dec 18 02:00 and Dec 18 13:00 UTC.
Recheck both anchors before freezing. New York is the volume comparison
timezone. H4 and D1 use the provisional H1 timing limits from the pilot.

The demo calendar expands the Spotware weekly sessions retrieved on Dec 19.
BTCUSD uses Europe/Bucharest and SPX500 (US 500) uses America/New_York.
The daily grid opens at 17:00 New York time. Refresh before Dec 23 21:59 UTC.
The API returned no holiday records. Historical exceptions remain unresolved.
Do not treat missing bars alone as evidence of a scheduled closure.

- BTCUSD lacks Dec 12 H1 opens 15:00 through 17:00 UTC.
- SPX500 lacks Nov 26 H1 opens 18:00 through 21:00 UTC, Nov 27 H1
  opens 19:00 through 21:00 UTC and Nov 26 H4 at 18:00 UTC.

From the project root, check each setup with the demo watcher.

```sh
python manage.py watch_candidates --setup config/demo/BTCUSD/setup.json --calendar config/demo/broker-calendar.json --once
python manage.py watch_candidates --setup config/demo/SPX500/setup.json --calendar config/demo/broker-calendar.json --once
```

No publisher snapshot is configured. News remains unknown. See the
[live workflow pilot](../../docs/validation/2026-12-19/live-workflow-pilot.md)
for setup review, freeze and monitoring.

## Continuous two-direction discovery

The user timer `trading-agent-auto-h1.timer` runs `manage.py auto_h1`
at 10 seconds past every fifth minute UTC while the user manager is running.
The command reads session, feed ID and timing limits from each setup file.
The static direction and origin apply only to the single-setup watcher.

The demo scanner checks the broker week against the saved calendar before
extending it in memory. Changed hours or holiday metadata require review.
Missing candles block the symbol. On a valid snapshot it checks frozen lines
before finding the latest intact line per direction among the last 100
completed H1 candles. Signals require a later close. The installed service uses
`--telegram` to forward newly published review notices to the configured chat.
A manual run without this flag publishes locally only. Avoid running a second
publisher for the same setups. Telegram failures are logged without automatic
retry. Notices can be delayed by the polling interval. No orders are submitted.

```sh
systemctl --user list-timers trading-agent-auto-h1.timer
journalctl --user -u trading-agent-auto-h1.service -n 20
systemctl --user disable --now trading-agent-auto-h1.timer
```

## Four-symbol schedule

The existing timer now checks EURUSD, XAUUSD, BTCUSD and SPX500 on both
H1 and M15 every five minutes. EURUSD and XAUUSD use London for volume
comparisons and have automatic discovery profiles only. Their sessions
come from the Spotware demo weekly schedule captured on 2026-12-19.
The other two profiles retain New York. The command name remains auto_h1.

H1 checks continuation lines. M15 uses the local range rule from replay.
At each completed M15 close it looks for the shortest qualifying range
of 12 to 64 bars, with at least two independent reactions per edge.
A later candle must close through the frozen boundary with a qualifying
body and wick. A missed close invalidates the range. H4 and D1 are optional
context for M15. M5 and M15 validation remain mandatory. Each reviewable
candidate gets separate initial, halfway and expiry notices. The five-minute
timer can delay the halfway reminder until the next poll. Automated order
entry is disabled.

The first combined run on 2026-12-19 at 14:18 UTC froze a BTCUSD M15 range
for the 14:15 close while missing H1 history blocked that timeframe.
The other three markets were closed. Verify open-session behavior separately.
