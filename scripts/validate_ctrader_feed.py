"""Gate read-only cTrader bias diagnostics and manual-entry quote preflights."""
import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import selectors
import sqlite3
import subprocess
import sys
import time

from market.bias import MarketBiasV2
from market.news_gate import SYMBOLS, assess_news, read_news
from market.setup_rules import spread_gate
from market.data_validation import (
    DEFAULTS, Calendar, Candle, ClockReading, MarketDataValidator, Override, Quote, Session,
    Status, utc_label, utc_ms,
)

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Series:
    symbol: str
    timeframe: str


def read_config(path, environment):
    data = json.loads(path.read_text())
    if data.pop('environment') != environment:
        raise ValueError('Broker calendar environment does not match the selected endpoint.')
    calendars = {}
    for symbol, calendar in data.pop('symbols').items():
        calendars[symbol] = Calendar(
            utc_ms(calendar['verified_from']), utc_ms(calendar['verified_until']),
            tuple(Session(utc_ms(row['open']), utc_ms(row['close']), row['name'])
                  for row in calendar['sessions']),
            calendar['alignment_seconds'],
            calendar.get('alignment_timezones', {}),
        )
    overrides = [Override(**rule) for rule in data.pop('overrides', [])]
    if data:
        raise ValueError('Unknown validation configuration field.')
    return MarketDataValidator(calendars, overrides)


class SystemClock:
    """Use systemd-timesyncd health; read the wall clock anew for every check."""

    def __init__(self):
        self.refresh_at = 0
        self.synchronized = False
        self.offset_ms = None

    def __call__(self):
        if time.monotonic() >= self.refresh_at:
            self.synchronized, self.offset_ms = self._health()
            self.refresh_at = time.monotonic() + 15
        return ClockReading(time.time_ns() // 1_000_000, self.synchronized, self.offset_ms)

    @staticmethod
    def _health():
        def query(*args):
            return subprocess.run(['timedatectl', *args], cwd=ROOT, capture_output=True,
                                  text=True, check=True, timeout=2, env={'LC_ALL': 'C.UTF-8'}).stdout

        try:
            if query('show', '-p', 'NTPSynchronized', '--value').strip() != 'yes':
                return False, None
            status = query('timesync-status')
        except (OSError, subprocess.SubprocessError):
            return False, None
        match = re.search(r'^\s*Offset:\s*([+-]?\d+(?:\.\d+)?)\s*(ns|us|µs|μs|ms|s)\s*$', status, re.MULTILINE)
        if not match or not re.search(r'^\s*Leap:\s*normal\s*$', status, re.MULTILINE):
            return False, None
        scale = {'ns': .000001, 'us': .001, 'µs': .001, 'μs': .001, 'ms': 1, 's': 1000}
        return True, float(match[1]) * scale[match[2]]


class CTraderFeed:
    """Use the existing read-only broker client for all requested series."""

    def __init__(self, environment, symbols):
        self.cmd = ['node', str(ROOT / 'scripts/ctrader_feed.mjs'), '--validation-stream']
        if environment == 'demo':
            self.cmd.append('--demo')
        for symbol in sorted(set(symbols)):
            self.cmd.extend(['--symbol', symbol])
        self.process = None

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

    def read(self, plans):
        try:
            if self.process is None or self.process.poll() is not None:
                self.close()
                self.process = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                cwd=ROOT, text=True, encoding='utf-8')
            self.process.stdin.write(json.dumps(plans) + '\n')
            self.process.stdin.flush()
            with selectors.DefaultSelector() as selector:
                selector.register(self.process.stdout, selectors.EVENT_READ)
                if not selector.select(timeout=12 * (len(plans) + 4)):
                    raise TimeoutError
                records = json.loads(self.process.stdout.readline())
            result = {Series(row['symbol'], row['timeframe']): row for row in records}
            if len(result) != len(records) or set(result) != {Series(plan['symbol'], plan['timeframe']) for plan in plans}:
                raise ValueError('Mismatched response.')
            return result
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self.close()
            raise ConnectionError('cTrader feed disconnected or returned an invalid response.') from None


class ScanLedger:
    """Atomically claim a trigger once across retries, reconnects, and local processes."""

    def __init__(self, path):
        self.connection = sqlite3.connect(path)
        with self.connection:
            self.connection.execute(
                'CREATE TABLE IF NOT EXISTS scan_claims ('
                'stream TEXT, symbol TEXT, timeframe TEXT, candle_open INTEGER, '
                'PRIMARY KEY (stream, symbol, timeframe, candle_open))'
            )
            self.connection.execute(
                'CREATE TABLE IF NOT EXISTS scan_diagnostics ('
                'stream TEXT, symbol TEXT, timeframe TEXT, candle_open INTEGER, '
                'fingerprint TEXT NOT NULL, analysis TEXT NOT NULL, '
                'PRIMARY KEY (stream, symbol, timeframe, candle_open))'
            )

    def diagnostic(self, stream, series, opened, candles, analyze):
        key = (stream, series.symbol, series.timeframe, opened)
        inputs = [
            (c.open_ms, float(c.open), float(c.high), float(c.low), float(c.close), c.tick_volume)
            for c in candles
        ]
        fingerprint = hashlib.sha256(json.dumps(inputs, allow_nan=False).encode()).hexdigest()
        lookup = ('SELECT fingerprint, analysis FROM scan_diagnostics '
                  'WHERE stream=? AND symbol=? AND timeframe=? AND candle_open=?')
        saved = self.connection.execute(lookup, key).fetchone()
        if saved is None:
            with self.connection:
                self.connection.execute('INSERT OR IGNORE INTO scan_claims VALUES (?, ?, ?, ?)', key)
                saved = self.connection.execute(lookup, key).fetchone()
                if saved is None:
                    analysis = analyze(candles)
                    self.connection.execute('INSERT INTO scan_diagnostics VALUES (?, ?, ?, ?, ?, ?)',
                                            (*key, fingerprint, json.dumps(analysis, allow_nan=False)))
                    return 'AVAILABLE', analysis, True
        if saved[0] != fingerprint:
            return 'REVISED_INPUT', None, False
        return 'AVAILABLE', json.loads(saved[1]), False

    def close(self):
        self.connection.close()


def result_record(result, retry_count, recovery_ms=None):
    return {
        'symbol': result.symbol,
        'timeframe': result.timeframe,
        'status': result.status,
        'evaluated_at': utc_label(result.evaluated_ms),
        'expected_candle_open': utc_label(result.expected.open_ms if result.expected else None),
        'expected_candle_close': utc_label(result.expected.close_ms if result.expected else None),
        'actual_candle_open': utc_label(result.actual_ms),
        'quote_age_s': result.quote_age_s,
        'clock_offset_ms': result.clock_offset_ms,
        'future_data_offset_ms': result.future_offset_ms,
        'thresholds': asdict(result.thresholds),
        'reason': result.reason,
        'retry_count': retry_count,
        'recovery_timestamp': utc_label(recovery_ms),
        'observed_candle_delay_ms': result.arrival_delay_ms,
        'observed_after_grace': (result.arrival_delay_ms > result.thresholds.candle_grace_s * 1000
                                 if result.arrival_delay_ms is not None else None),
        'missing_candles': [utc_label(value) for value in result.missing_opens],
        'duplicate_candles': result.duplicate_count,
    }


@dataclass
class PollState:
    marker: tuple | None = None
    retries: int = 0
    next_poll_s: float = 0
    observed_open_ms: int | None = None
    observed_delay_ms: int | None = None


class CTraderGate:
    def __init__(self, validator, feed, clock, *, lookback):
        self.validator = validator
        self.feed = feed
        self.clock = clock
        self.lookback = lookback

    def _read(self, batch, *, quote_only=False):
        now = self.clock().now_ms
        plans = []
        for series in batch:
            symbol, timeframe = series.symbol, series.timeframe
            calendar = self.validator.calendars.get(symbol)
            if not (calendar and timeframe in calendar.alignment_seconds
                    and calendar.verified_from_ms <= now < calendar.verified_until_ms
                    and calendar.session_at(now)):
                continue
            lookback = 1 if quote_only else self.lookback
            slots = calendar.closed_slots(timeframe, now, lookback)
            if len(slots) == lookback:
                plans.append(dict(symbol=symbol, timeframe=timeframe, from_ms=slots[0].open_ms,
                                  count=lookback + 2, quote_only=quote_only))
        try:
            return self.feed.read(plans) if plans else {}, True
        except ConnectionError:
            return {}, False

    def _check(self, series, row, connected, *, entry=False, expected_open_ms=None):
        try:
            candles = tuple(Candle(**bar) for bar in row.get('candles', ()))
            quote = Quote(**row['quote']) if row.get('quote') is not None else None
            error = row.get('error')
        except (TypeError, ValueError, KeyError):
            candles, quote, error = (), None, 'Malformed cTrader market data.'
        return self.validator.validate(
            series.symbol, series.timeframe, clock=self.clock(), candles=candles, quote=quote,
            lookback=1 if entry else self.lookback, connected=connected, error=error,
            entry=entry, expected_open_ms=expected_open_ms)

    def preflight(self, series, expected_open_ms):
        """Return a current market-data check for a reviewed manual entry."""
        payload, connected = self._read([series], quote_only=True)
        self.entry_quote = payload.get(series, {}).get("quote")
        return self._check(series, payload.get(series, {}), connected, entry=True,
                           expected_open_ms=expected_open_ms)


class BiasDiagnostics(CTraderGate):
    def __init__(self, validator, feed, clock, *, series, lookback, ledger, stream,
                 analyze, emit, monotonic=time.monotonic):
        super().__init__(validator, feed, clock, lookback=lookback)
        self.state = {item: PollState() for item in series}
        self.ledger = ledger
        self.stream = stream
        self.analyze = analyze
        self.emit = emit
        self.monotonic = monotonic
        self.metrics = Counter()
        self.timing_maxima = {}

    def poll(self):
        now = self.monotonic()
        due = [series for series, state in self.state.items() if state.next_poll_s <= now]
        payload, connected = self._read(due)
        results = []
        for series in due:
            state = self.state[series]
            result = self._check(series, payload.get(series, {}), connected)
            opened = result.expected.open_ms if result.expected else None
            reason = None if result.status in (Status.STALE_QUOTE, Status.FUTURE_TIMESTAMP) else result.reason
            marker = (result.status, reason, opened, bool(result.duplicate_count))
            old_marker = state.marker
            if old_marker is None or old_marker[2] != opened:
                state.retries = 0
            elif old_marker[0] != Status.VALID:
                state.retries += 1
            recovery = result.evaluated_ms if result.valid and old_marker and old_marker[0] != Status.VALID else None
            if state.observed_open_ms != opened:
                state.observed_open_ms, state.observed_delay_ms = opened, None
            if state.observed_delay_ms is None and result.arrival_delay_ms is not None:
                state.observed_delay_ms = result.arrival_delay_ms
                if state.observed_delay_ms > result.thresholds.candle_grace_s * 1000:
                    self.metrics['candles_observed_after_grace'] += 1

            record = result_record(result, state.retries, recovery)
            if state.observed_delay_ms is not None:
                record['observed_candle_delay_ms'] = state.observed_delay_ms
                record['observed_after_grace'] = state.observed_delay_ms > result.thresholds.candle_grace_s * 1000
            self.metrics[str(result.status)] += 1
            self.metrics['repeat_candle_rows'] += result.duplicate_count
            maxima = self.timing_maxima.setdefault(f'{series.symbol}/{series.timeframe}', {})
            for field in ('observed_candle_delay_ms', 'quote_age_s', 'future_data_offset_ms'):
                value = record[field]
                if value is not None:
                    maxima[field] = max(value, maxima.get(field, value))
            analyzed = False
            analysis_status = 'BLOCKED'
            if result.candles and result.status in (Status.VALID, Status.STALE_QUOTE):
                analysis_status, analysis, analyzed = self.ledger.diagnostic(
                    self.stream, series, opened, result.candles, self.analyze
                )
                if analysis_status == 'AVAILABLE':
                    record['bias_diagnostic'] = analysis
            record['candle_analysis_status'] = analysis_status
            record['quote_stale'] = result.status == Status.STALE_QUOTE
            if analyzed:
                self.metrics['analyses'] += 1
            marker += (analysis_status,)
            state.marker = marker
            # A late result is recoverable. Only the claim prevents rerunning analysis.
            retry = result.thresholds.retry_s
            if result.status == Status.WAITING_FOR_CANDLE and result.expected and result.missing_opens:
                until_expired = result.expected.close_ms + result.thresholds.candle_grace_s * 1000 + 1 - result.evaluated_ms
                retry = min(retry, until_expired / 1000)
            state.next_poll_s = now + retry
            if old_marker != marker or analyzed:
                self.emit(record)
            results.append(result)
        return results


def entry_market_checks(gate, series, expected_open_ms, *, environment, spread_history=None,
                        news_calendar=None, news_max_age_s=None):
    """Check the current quote, spread and calendar against the reviewed candle."""
    outcome = gate.preflight(series, expected_open_ms)
    if outcome.reason == 'No usable paired bid/ask quote.':
        time.sleep(.5)
        outcome = gate.preflight(series, expected_open_ms)
    record = result_record(outcome, 0)
    spread = {'status': 'BLOCK_QUOTE' if outcome.status == Status.STALE_QUOTE else 'BLOCK_HISTORY'}
    if outcome.valid and spread_history:
        history = json.loads(spread_history.read_text())
        if history['symbol'] != series.symbol or history['environment'] != environment:
            raise ValueError('Spread history source mismatch.')
        spread = spread_gate(Quote(**gate.entry_quote), [Quote(**row) for row in history['quotes']],
                             history['session'], gate.clock().now_ms)
    record['spread'] = spread
    record['preflight_passed'] = outcome.valid and spread['status'] == 'NORMAL'
    if (environment == 'live' and series.symbol in SYMBOLS) or news_calendar is not None:
        record['market_preflight_passed'] = record['preflight_passed']
        record['news'] = assess_news(read_news(news_calendar), series.symbol,
                                     gate.clock().now_ms, news_max_age_s or 1)
        record['preflight_passed'] &= record['news']['status'] == 'NEWS CLEAR'
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calendar', required=True, type=Path)
    parser.add_argument('--symbol', action='append', required=True, help='Exact cTrader broker symbol.')
    parser.add_argument('--timeframe', action='append', choices=DEFAULTS, required=True)
    parser.add_argument('--live', action='store_true', help='Use the read-only live endpoint. Defaults to demo.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--watch', action='store_true')
    mode.add_argument('--entry-preflight', metavar='REVIEWED_CANDLE_OPEN')
    parser.add_argument('--spread-history', type=Path, help='Paired quote history for manual entry preflight.')
    parser.add_argument('--news-calendar', type=Path, help='Verified publisher snapshot for entry preflight.')
    parser.add_argument('--news-max-age-s', type=int, help='Maximum age of the publisher snapshot.')
    parser.add_argument('--state', type=Path, help='Dedicated SQLite claim file. Required for bias diagnostics.')
    parser.add_argument('--lookback', type=int, default=100)
    args = parser.parse_args()
    if (args.news_calendar is None) != (args.news_max_age_s is None) or (
        args.news_max_age_s is not None and args.news_max_age_s <= 0
    ):
        parser.error('Set --news-calendar and a positive --news-max-age-s together.')

    def emit(record):
        print(json.dumps(record, allow_nan=False), flush=True)

    env = 'live' if args.live else 'demo'
    series = [Series(symbol, timeframe) for symbol in dict.fromkeys(args.symbol)
              for timeframe in dict.fromkeys(args.timeframe)]
    classifier = MarketBiasV2()
    config = classifier.config
    minimum = max(config.er_fast + 1, config.er_slow + 1,
                  config.ema_period + config.slope_period, 2 * config.adx_period)
    try:
        validator = read_config(args.calendar, env)
        with closing(CTraderFeed(env, args.symbol)) as feed:
            clock = SystemClock()
            if args.entry_preflight:
                if len(series) != 1:
                    parser.error('Entry preflight requires exactly one symbol and timeframe.')
                gate = CTraderGate(validator, feed, clock, lookback=1)
                record = entry_market_checks(
                    gate, series[0], utc_ms(args.entry_preflight), environment=env,
                    spread_history=args.spread_history, news_calendar=args.news_calendar,
                    news_max_age_s=args.news_max_age_s,
                )
                emit(record)
                return 0 if record['preflight_passed'] else 1
            if args.state is None:
                parser.error('Bias diagnostics require --state.')
            if not minimum <= args.lookback <= 500:
                parser.error(f'Bias diagnostics require --lookback {minimum}..500.')
            with closing(ScanLedger(args.state)) as ledger:
                gate = BiasDiagnostics(validator, feed, clock, series=series, lookback=args.lookback,
                                       ledger=ledger, stream=f'cTrader/{env}/bias-v2-diagnostic/{args.lookback}',
                                       analyze=classifier.classify, emit=emit)
                results = gate.poll()
                if not args.watch:
                    return 0 if results and all(result.valid for result in results) else 1
                try:
                    while True:
                        wait = min(state.next_poll_s for state in gate.state.values()) - time.monotonic()
                        time.sleep(max(0, wait))
                        gate.poll()
                except KeyboardInterrupt:
                    emit({'metrics': dict(gate.metrics), 'timing_maxima': gate.timing_maxima})
                    return 0
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.exit(2, f'Validation command failed: {error}\n')


if __name__ == '__main__':
    sys.exit(main())
