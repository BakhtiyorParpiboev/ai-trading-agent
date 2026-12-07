"""Reproduce the TradingView CSV evaluation without modifying the database."""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from market.bias import BiasConfig, MarketBiasV2, validated
from market.trendline_anchor import AnchorConfig, TrendlineAnchorV1


def load(path, timeframe, now):
    hours = {'1H': 1, '4H': 4, '1D': 24}[timeframe]
    duration = timedelta(hours=hours)
    candles = []
    with path.open() as handle:
        for row in csv.DictReader(handle):
            candle = SimpleNamespace(
                opened_at=datetime.fromtimestamp(int(row['time']), timezone.utc),
                instrument='EUR/USD', timeframe=timeframe,
                **{key: float(row[key]) for key in ('open', 'high', 'low', 'close')})
            candles.append(candle)
    validated(candles)
    times = [bar.opened_at for bar in candles]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError('Duplicate or out-of-order timestamps')
    completed = [bar for bar in candles if bar.opened_at + duration <= now]
    audit = dict(file=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                 rows=len(candles), completed=len(completed), excluded=len(candles)-len(completed),
                 first_open=times[0].isoformat(), last_open=times[-1].isoformat(),
                 interval_hours=dict(Counter(str((b-a).total_seconds()/3600) for a,b in zip(times,times[1:]))))
    return completed, duration, audit


def summarize(rows):
    result = {'observations':len(rows)}
    version = 'bias_v2'
    outcomes = {}
    for label in ('BULLISH', 'BEARISH', 'SIDEWAYS', 'NEUTRAL', 'DIRECTIONAL'):
        for horizon in (12,24):
            subset = [row for row in rows if str(horizon) in row['forward_returns'] and
                      (row[version] == label or label == 'DIRECTIONAL' and row[version] in ('BULLISH','BEARISH'))]
            returns = [row['forward_returns'][str(horizon)] for row in subset]
            signed = [value * (-1 if row[version]=='BEARISH' else 1) for row,value in zip(subset, returns)]
            directional = label in ('BULLISH','BEARISH','DIRECTIONAL')
            outcomes[f'{label}_{horizon}'] = dict(n=len(subset),
                mean_return=sum(returns)/len(returns) if returns else None,
                directional_hit_rate=sum(value>0 for value in signed)/len(signed) if signed and directional else None,
                mean_directional_return=sum(signed)/len(signed) if signed and directional else None)
    result[version] = dict(frequencies=dict(Counter(row[version] for row in rows)),
        changes=sum(a[version]!=b[version] for a,b in zip(rows,rows[1:])), outcomes=outcomes)
    return result


def evaluate(candles, duration, config):
    v2 = MarketBiasV2(config)
    start = max(config.er_fast+1,config.er_slow+1,
                config.ema_period+config.slope_period,2*config.adx_period)-1
    rows = []
    anchor = TrendlineAnchorV1(AnchorConfig(enabled=True))
    anchor_states = Counter()
    seen = {}
    transitions = []
    causality_checks = 0
    for index, bar in enumerate(candles):
        as_of = bar.opened_at + duration
        history = candles[:index+1]
        anchor_result = anchor.analyze(history, symbol='EUR/USD', timeframe=bar.timeframe, as_of=as_of)
        anchor_states[anchor_result['status']] += 1
        for candidate in anchor_result['candidates']:
            key = '|'.join([candidate['line_type'],candidate['anchor_a']['timestamp'],candidate['anchor_b']['timestamp']])
            previous = seen.get(key)
            if previous is None or previous['status'] != candidate['status']:
                transitions.append(dict(key=key, observed_at=as_of.isoformat(), **candidate))
            if datetime.fromisoformat(candidate['detected_at']) > as_of:
                raise AssertionError('Future anchor leaked into evaluation')
            seen[key] = candidate
        if index in (99,199,len(candles)-1):
            full_result = anchor.analyze(candles, symbol='EUR/USD', timeframe=bar.timeframe,as_of=as_of)
            assert full_result == anchor_result, 'Anchor replay differs when future rows supplied'
            causality_checks += 1
        if index < start:
            continue
        row = v2.classify(history)
        row.update(opened_at=bar.opened_at.isoformat(),
                   decided_at=as_of.isoformat(), index=index)
        row['forward_returns'] = {str(h):candles[index+h].close/bar.close-1 for h in (12,24) if index+h < len(candles)}
        rows.append(row)
    return dict(config=asdict(config), summary=summarize(rows),
                last_100_summary=summarize(rows[-100:]), observations=rows,
                anchors=dict(config=asdict(anchor.config), states=dict(anchor_states),
                             unique_returned_lines=len(seen), causal_checks=causality_checks,
                             latest=anchor_result, transitions=transitions))


def replay_bias_gate(h1, h4, daily):
    """Apply V2 direction and daily context at each completed 1H candle."""
    directions = {'BULLISH', 'BEARISH'}
    contexts = [
        ([datetime.fromisoformat(row['decided_at']) for row in rows],
         [row['bias_v2'] for row in rows])
        for rows in (h4, daily)
    ]
    counts = Counter()
    bars, duration = h1
    for bar in bars:
        closed_at = bar.opened_at + duration
        labels = []
        for closes, biases in contexts:
            index = bisect_right(closes, closed_at) - 1
            labels.append(biases[index] if index >= 0 else None)
        bias, context = labels
        if None in labels:
            counts['insufficient_history'] += 1
        elif bias not in directions:
            counts[f'{bias.lower()}_4h'] += 1
        elif context in directions and context != bias:
            counts['daily_conflict'] += 1
        else:
            counts[f'allowed_{bias.lower()}'] += 1
    return dict(counts)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--h1',type=Path,required=True)
    parser.add_argument('--h4',type=Path,required=True)
    parser.add_argument('--daily',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--as-of', type=datetime.fromisoformat)
    parser.add_argument('--config', default='{}', help='JSON BiasConfig overrides')
    args=parser.parse_args()
    try:
        config = BiasConfig(**json.loads(args.config))
    except (TypeError, ValueError) as error:
        parser.error(f'invalid --config: {error}')
    now = args.as_of or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        parser.error('--as-of must include a UTC offset')
    result=dict(evaluated_at=now.isoformat(), datasets={})
    hourly = None
    for timeframe,path in [('1H',args.h1),('4H',args.h4),('1D',args.daily)]:
        candles,duration,audit=load(path,timeframe,now)
        if timeframe == '1H':
            hourly = candles, duration
        result['datasets'][timeframe]=dict(audit=audit,**evaluate(candles,duration,config))
        print(timeframe,json.dumps(result['datasets'][timeframe]['summary']))
    result['v2_bias_gate'] = replay_bias_gate(
        hourly, result['datasets']['4H']['observations'], result['datasets']['1D']['observations'])
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
