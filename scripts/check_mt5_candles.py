"""Inspect an MT5 demo candle snapshot during an open market session."""

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal


PERIOD_SECONDS = {'PERIOD_M15': 900, 'PERIOD_H1': 3600, 'PERIOD_H4': 14400, 'PERIOD_D1': 86400}
SYMBOLS = ('EURUSD', 'XAUUSD')


def utc_label(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def matches_symbol(symbol, requested):
    names = ('XAUUSD', 'GOLD') if requested == 'XAUUSD' else (requested,)
    return any(symbol == name or symbol.startswith((name + '.', name + '-', name + '_'))
               for name in names)


def summarize_series(rows, duration, offset):
    if not rows or rows[-1]['status'] != 'current':
        return {'status': 'unavailable'}

    current = rows[-1]
    completed = rows[:-1]
    times = [int(row['server_time_s']) for row in rows]
    observed = int(current['observed_utc_s'])
    expected_current = (observed + offset) // duration * duration
    invalid = 0
    for row in completed:
        open_, high, low, close = (float(row[key]) for key in ('open', 'high', 'low', 'close'))
        valid = (row['status'] == 'closed' and all(math.isfinite(x) and x > 0 for x in (open_, high, low, close))
                 and low <= min(open_, close) <= max(open_, close) <= high
                 and int(row['tick_volume']) > 0 and int(row['spread_points']) >= 0)
        invalid += not valid

    gaps = [(before, after) for before, after in zip(times, times[1:]) if after - before > duration]
    return {
        'completed_bars': len(completed),
        'latest_completed_open_utc': utc_label(times[-2] - offset) if completed else None,
        'last_completed_is_previous_slot': bool(completed and times[-2] == expected_current - duration),
        'current_matches_open_session_grid': times[-1] == expected_current,
        'invalid_completed_bars': invalid,
        'duplicate_timestamps': len(times) - len(set(times)),
        'out_of_order_pairs': sum(before > after for before, after in zip(times, times[1:])),
        'off_grid_timestamps': sum(timestamp % duration != 0 for timestamp in times),
        'timestamp_gaps_all_history': len(gaps),
        'recent_gaps_server_clock': [
            [utc_label(before).removesuffix('+00:00'), utc_label(after).removesuffix('+00:00')]
            for before, after in gaps if after >= expected_current - 172800
        ],
        'chart_price_mode': current['chart_price_mode'],
    }


def inspect_snapshot(rows, offset):
    series = defaultdict(list)
    quotes = {}
    for row in rows:
        if row['kind'] == 'bar':
            series[row['symbol'], row['timeframe']].append(row)
        if row['kind'] == 'quote':
            quotes[row['symbol']] = dict(status=row['status'])
            if row['status'] == 'ok':
                spread = Decimal(row['ask']) - Decimal(row['bid'])
                quotes[row['symbol']].update(bid=row['bid'], ask=row['ask'], spread=str(spread))
    captured_symbols = set(quotes) | {symbol for symbol, _ in series}
    captured_symbols.update(requested for requested in SYMBOLS
                            if not any(matches_symbol(symbol, requested) for symbol in captured_symbols))
    return {
        'capture_complete': bool(rows and rows[-1]['kind'] == 'end' and rows[-1]['status'] == 'ok'),
        'quotes': quotes,
        'bars': {
            f'{symbol}/{period.removeprefix("PERIOD_")}': summarize_series(series[symbol, period], duration, offset)
            for symbol in sorted(captured_symbols) for period, duration in PERIOD_SECONDS.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_path')
    parser.add_argument('--server-offset-hours', required=True, type=int,
                        help='Confirmed MT5 server UTC offset at the snapshot. Historical gaps use the raw server clock.')
    args = parser.parse_args()
    with open(args.csv_path, encoding='ascii', newline='') as handle:
        report = inspect_snapshot(list(csv.DictReader(handle)), args.server_offset_hours * 3600)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
