"""Read MT5 candles and run the project's existing V2 market-bias classifier."""

import argparse
import csv
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from market.bias import BiasConfig, MarketBiasV2
from scripts.check_mt5_candles import PERIOD_SECONDS, inspect_snapshot


DEFAULT_SNAPSHOT = (
    Path.home() / '.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/mt5-agent-snapshot.csv'
)
NEW_YORK = ZoneInfo('America/New_York')
MAX_SNAPSHOT_AGE_SECONDS = 60  # The pilot publisher runs every 15 seconds.


def analyze(rows, *, evaluated, offset, live):
    report = inspect_snapshot(rows, offset)
    report['evaluated_utc'] = datetime.fromtimestamp(evaluated, timezone.utc).isoformat()
    report['mode'] = 'live_snapshot' if live else 'captured_snapshot'
    if not report['capture_complete']:
        return dict(report, status='unavailable', reason='Disconnected or incomplete MT5 snapshot.')
    if live and not 0 <= evaluated - int(rows[-1]['observed_utc_s']) <= MAX_SNAPSHOT_AGE_SECONDS:
        return dict(report, status='unavailable', reason='MT5 publisher snapshot is stale or future-dated.')

    classifier = MarketBiasV2()
    config: BiasConfig = classifier.config
    minimum = max(config.er_fast + 1, config.er_slow + 1,
                  config.ema_period + config.slope_period, 2 * config.adx_period)
    candles = defaultdict(list)
    for row in rows:
        if row['kind'] == 'bar' and row['status'] == 'closed':
            candles[row['symbol'], row['timeframe']].append(row)

    for pair, result in report['bars'].items():
        symbol, period = pair.split('/')
        raw_period = f'PERIOD_{period}'
        duration = PERIOD_SECONDS[raw_period]
        completed = candles[symbol, raw_period]
        if not (result.get('completed_bars', 0) >= minimum
                and result['current_matches_open_session_grid']
                and result['last_completed_is_previous_slot']
                and not any(result[key] for key in ('invalid_completed_bars', 'duplicate_timestamps',
                                                    'out_of_order_pairs', 'off_grid_timestamps'))):
            result['bias_status'] = 'unavailable'
            continue
        expected = (evaluated + offset) // duration * duration - duration
        if int(completed[-1]['server_time_s']) != expected:
            result['bias_status'] = 'awaiting_completed_bar'
            continue
        result['bias_status'] = 'available'
        result['v2'] = classifier.classify(SimpleNamespace(
            **{key: row[key] for key in ('open', 'high', 'low', 'close')}
        ) for row in completed)

    available = sum(result['bias_status'] == 'available' for result in report['bars'].values())
    report['status'] = ('available' if available == len(report['bars'])
                        else 'partial' if available else 'unavailable')
    return report


def read_report(args):
    try:
        with (args.capture or args.snapshot).open(encoding='ascii', newline='') as handle:
            rows = list(csv.DictReader(handle))
        evaluated = int(rows[-1]['observed_utc_s']) if args.capture and rows else int(time.time())
        hours = args.server_offset_hours
        if hours is None:
            hours = 7 + int(datetime.fromtimestamp(evaluated, NEW_YORK).utcoffset().total_seconds() / 3600)
        return analyze(rows, evaluated=evaluated, offset=hours * 3600, live=args.capture is None)
    except (OSError, ValueError, ArithmeticError, KeyError, TypeError) as error:
        return {'status': 'unavailable', 'reason': f'Cannot read the MT5 snapshot: {error}'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group()
    paths.add_argument('--snapshot', type=Path, default=DEFAULT_SNAPSHOT)
    paths.add_argument('--capture', type=Path, help='Analyze a saved snapshot at its recorded time.')
    parser.add_argument('--watch', action='store_true',
                        help='Poll the publisher and emit one JSON line on each new bar or availability change.')
    parser.add_argument('--server-offset-hours', type=int, choices=(2, 3),
                        help='Override the pilot assumption that MT5 follows the New York DST change.')
    args = parser.parse_args()
    if args.watch:
        if args.capture:
            parser.error('--watch requires the live snapshot')
        previous = None
        try:
            while True:
                result = read_report(args)
                state = (result['status'], result.get('reason'), tuple(
                    (pair, series.get('bias_status'), series.get('latest_completed_open_utc'))
                    for pair, series in result.get('bars', {}).items()
                ), tuple(
                    (symbol, quote['status']) for symbol, quote in result.get('quotes', {}).items()
                ))
                if state != previous:
                    print(json.dumps(result, allow_nan=False), flush=True)
                    previous = state
                time.sleep(5)
        except KeyboardInterrupt:
            return

    result = read_report(args)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(1 if result['status'] == 'unavailable' else 0)


if __name__ == '__main__':
    main()
