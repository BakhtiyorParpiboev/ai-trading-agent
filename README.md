# Forex-first AI Trading Agent

See [MVP scope](MVP_SCOPE.md) for the strategy rules and demo acceptance checks.
See the [MVP feed decision and offline replay procedure](docs/research/mvp-feed-evaluation.md)
for provider roles, data rights, and the CSV input contract.

For the feed-quality phase, start with the [agent handoff guide](docs/AGENTS.md).

## Local development

Create a local PostgreSQL database and role. Django defaults to database `trading`, role `trading`, and `127.0.0.1:5432`. Set `PGDATABASE`, `PGUSER`, `PGHOST`, `PGPORT`, and `PGPASSWORD` as needed for your local instance.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py load_demo_data
python manage.py runserver 9000
```

Open `http://127.0.0.1:9000/` for Django’s starter page. The demo command
loads three synthetic EUR/USD candles, two proposals, three human decisions
(Wait, Take, and Pass), and three fills (entry, TP1, and TP2). Rerunning it
keeps existing candles and restores the synthetic journal records by their
fixed IDs. Use `python manage.py load_sample_candles` for candles alone.

Each proposal stores its rule version, setup and trigger timeframes, evidence,
and any planned prices. A proposal can have multiple decisions. Each fill
belongs to a specific decision and reaches the original proposal through
`fill.decision.proposal`. Fill quantities use instrument units. When recorded,
`realized_r` is the fill's contribution based on the original position risk.

## Read market data directly from cTrader

Use Node.js 22 or newer. The snapshot command connects to the cTrader live
endpoint by default. Pass `--demo` to test an authorized cTrader demo account.
Set `CTRADER_CLIENT_ID` and `CTRADER_CLIENT_SECRET` in the workspace `.env`.

```sh
node scripts/ctrader_feed.mjs --app-only
```

To fetch market data, use your app’s Playground in the cTrader Open API portal
to generate an access token with the **accounts** (view-only) scope. Authorize
the account you want to use and save the access token in `.env` as
`CTRADER_ACCESS_TOKEN`. If the token grants multiple accounts in the selected
environment, set `CTRADER_ACCOUNT_ID` to the intended cTrader API account ID.
[cTrader account authentication and Playground](https://help.ctrader.com/open-api/account-authentication/#use-the-playground)

```sh
node scripts/ctrader_feed.mjs --list-symbols
node scripts/ctrader_feed.mjs
```

The second command captures a timestamped bid/ask pair and recent M15, H1, H4,
and D1 candles with tick volume for EURUSD, XAUUSD, BTCUSD and SPX500. Use repeatable
`--symbol NAME` options for broker-specific names and `--bars 1..20` to change
the history count per timeframe. The snapshot uses nominal candle durations
to exclude forming bars. Its completeness flag describes which inputs
arrived. Quote freshness, broker session coverage, rollover and reconnect
behavior still need live validation before scanner use.

Use the schedule mode to read the account's current weekly symbol sessions,
time zones and any holiday entries. Verify dated historical exceptions and the
candle grid before using the metadata as a validator calendar.

```sh
node scripts/ctrader_feed.mjs --demo --symbol-schedule
```

## H1 candidate monitoring

The [candidate watcher](docs/validation/2026-12-19/live-workflow-pilot.md)
accepts EURUSD, XAUUSD, BTCUSD and SPX500. Use these keys in both setup and
calendar files. On demo, the feed resolves SPX500 to US 500 if the exact
symbol is absent. Check live account names separately.

Run one watcher per reviewed setup with its own pullback origin, direction,
session and verified broker calendar. Keep the H4 and D1 limits specific to
the feed. A qualifying signal schedules local review notifications through
`python manage.py publish_setup_notifications --watch`. Watchers stop when
the setup is consumed or invalidated. Registering an instrument alone does
not start a watcher or authorize a trade.

## Validate cTrader data before analysis

The read-only cTrader diagnostics run the existing V2 classifier only after
deterministic market-data validation. Supply verified broker trading windows
and candle alignment for the selected symbols. The command defaults to the
demo endpoint.

```sh
python -m scripts.validate_ctrader_feed --calendar /path/to/broker-calendar.json \
  --symbol EURUSD --symbol XAUUSD --timeframe M5 --timeframe M15 --timeframe H1 \
  --state /path/to/scan-claims.sqlite3 --watch
```

Omit `--watch` for a single check. Keep the same state file for retries and
local restarts. To recheck a reviewed manual entry, use one symbol, one
timeframe, and `--entry-preflight REVIEWED_CANDLE_OPEN` with the reviewed
candle's ISO timestamp. Add `--spread-history quotes.json` with matched historical
quotes. Missing history now blocks preflight. Check `preflight_passed` separately
from feed status. See the [spread schema and replay commands](docs/validation/2026-12-17/scanner.md). Keep the
existing human review, news, risk, and manual order steps.

See the [validation configuration and verification](docs/validation/2026-12-01/deterministic-market-validation.md)
for calendar format, limits, audit records and test coverage.

## Deterministic demo trade risk

Run the synthetic EURUSD example at the exact three-second quote age boundary.

```sh
.venv/bin/python manage.py check_demo_risk scripts/test_fixtures/demo-risk.json \
  --limits config/demo/risk-limits.example.json --now-ms 1800000003000
```

Expect PASS, 0.19 lots and 39.52 USD estimated loss against a 40 USD budget.
Advance the cutoff by one millisecond for BLOCK, quote_age and zero lots.
Check the JSON status even when the command exits successfully.
See [inputs and demo entry checks](config/demo/trade-risk.md) before using
a broker snapshot. A risk pass alone never authorizes entry.

## Backfilling candles from a CSV

`python manage.py backfill_candles` ingests completed OHLC candles from a CSV
pack. The CSV header must be exactly `time,open,high,low,close`, where `time`
is the bar open. Following the
[offline replay contract](docs/research/mvp-feed-evaluation.md), `time` is
treated as UTC Unix seconds by default.

```sh
python manage.py backfill_candles eurusd-1h.csv --timeframe 1H
python manage.py backfill_candles eurusd-1h.csv --timeframe 1H \
  --instrument EUR/USD --as-of 2026-11-16T00:00:00+00:00
```

The command normalizes every timestamp to UTC, then stores only completed
candles: a candle counts as complete when its open plus the timeframe's nominal
duration is at or before `--as-of` (default now, UTC). Still-forming candles are
skipped. Duplicate or out-of-order rows within the input are rejected, and
inserts deduplicate against the existing `(instrument, timeframe, opened_at)`
unique constraint, so reruns are idempotent.

Each series keeps a `BackfillCheckpoint` holding the last ingested `opened_at`
per `(instrument, timeframe)`. A later run skips rows at or before the
checkpoint, so an interrupted backfill resumes without reprocessing. Pass
`--reset-checkpoint` to re-scan a series from the start. Use
`--source-offset-minutes` for a feed whose `time` is a fixed-offset wall clock
rather than UTC (for example `-300` for a year-round UTC−05:00 source); the
instant is converted to UTC before storage.

Run the ingest tests with `python manage.py test market.test_backfill`.

## Experimental market bias V2.0

`market/bias.py` provides independent `MarketBiasV1` and `MarketBiasV2` classes.
V2 supplies the active 4H bias. V1 retains the original strict majority rule,
more than 65 of the last 100 candles, for historical comparisons.
V2 uses signed efficiency over 20/50 changes, an SMA-seeded EMA50 with a
five-candle slope, and Wilder-smoothed ADX14. ADX is seeded with the mean
of the first 14 DX values after 14 changes. All configuration lives in
`BiasConfig`. SIDEWAYS requires both absolute ER values below their respective
configurable limits and ADX below 20. Threshold equality yields NEUTRAL unless
another complete rule applies. Indicator keys use generic fast/slow names so
configuration changes keep the output meaningful.

Run the independent tests with `python -m unittest market.tests -v`.
After installing the project requirements and loading historical candles, run
`python manage.py compare_bias --symbol EUR/USD > comparison.json`.
Use `--config '{"adx_threshold":22}'` to override experimental parameters.
The command uses stored H1 candles by default and excludes candles whose
scheduled close is in the future. Direct classifier callers must supply a
single instrument/timeframe in chronological order with only closed candles.
Malformed OHLC values raise an error. Insufficient history returns NEUTRAL.
Enable DEBUG logging for `market.bias` to see classification reasons.

The replay evaluates both versions at the same timestamps after both have sufficient history.
The default starts at candle 100 for H1/4H and candle 55 for Daily. Returns are measured from the signal close to the close 12/24 observed
candles later. Missing future outcomes are excluded. False directional signals
are defined as zero or opposite signed forward movement. These are descriptive
price outcomes without costs or execution modelling. Timestamp gaps are counted,
including weekend closures, and are never filled. Investigate missing trading
hours before interpreting results. Labels are calculated only from each prefix.
The current replay recomputes indicators for each prefix and has quadratic runtime.

Synthetic steadily rising candles produce V1 BULLISH and V2 BULLISH,
agreement true, signed ER values 1, ADX 100 and a positive EMA slope.
These values validate calculations only. Historical accuracy remains unmeasured.
Regime-labelled accuracy and trend-change detection lag require an independently
defined reference dataset and remain pending. No parameter optimization is
implemented. Any future optimization must use chronological splits and exclude
forward outcomes crossing the train/test boundary.


## Multi-timeframe comparison and anchor diagnostics

Run comparisons separately for each timeframe. V2 periods count candles of the
selected timeframe. Daily V1 uses the documented 16-candle majority through
`TimeframeBiasV1`. H1/4H use the existing 100-candle V1 implementation.

```sh
python manage.py compare_bias --timeframe 1H
python manage.py compare_bias --timeframe 4H
python manage.py compare_bias --timeframe 1D
python manage.py analyze_anchors --enabled --timeframe 1H
python manage.py analyze_anchors --enabled --timeframe 4H --as-of 2026-11-01T00:00:00+00:00
python -m unittest market.tests market.test_trendline_anchor -v
```

`analyze_anchors` defaults to disabled. Explicit `--enabled` activates read-only
diagnostics for that invocation. Pass JSON `--config` overrides for experimental
parameters. The Python entry point is `TrendlineAnchorV1(AnchorConfig(enabled=True)).analyze(candles, symbol='EUR/USD', timeframe='1H', as_of=aware_datetime)`.
Inputs follow the existing Candle attributes. Results include pivots, candidates,
confirmation times, scores, feature values and close-violation evidence.

See [anchor research](docs/research/trendline-anchor-research.md) for inspection
findings, configurable defaults, tie handling, scoring conventions, coverage gaps
and historical validation requirements. Tests use synthetic data. The module
supports rising support and falling resistance. Descending support remains an
open extension relevant to the documented channel strategy.

## Day 4 V2 replay

Use `scripts/validate_history.py` for the active V2 research workflow. It
evaluates V2 on each timeframe and checks the 4H direction and daily context
at every completed 1H close. A sideways or neutral 4H label blocks the check.
An opposite directional daily label also blocks it. A sideways or neutral
daily label permits a directional 4H label. Missing V2 warmup history blocks
either timeframe. These counts measure bias eligibility to look for a setup.
The [strategy scope](MVP_SCOPE.md) describes the additional Daily structure,
anchor, volume, liquidity, macro, risk, and review requirements for V2 proposals.

Replaying the original TradingView sample with default V2 settings yielded
155 eligible checks out of 591, including 147 bearish and 8 bullish. Use
`--config '{"adx_threshold":22}'` to run a candidate configuration explicitly.
Compare candidate settings against independent chart labels before choosing new
defaults. Keep a later period reserved for evaluation.
