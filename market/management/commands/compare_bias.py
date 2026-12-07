"""Replay stored candles with causal classifications and forward outcome summaries."""
import json
from collections import Counter
from dataclasses import asdict
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from market.bias import BiasConfig, MarketBiasV2
from market.models import Candle
from market.bias_timeframes import TimeframeBiasV1


class Command(BaseCommand):
    help = 'Compare V1 and V2 on stored closed candles. Defaults to H1.'

    def add_arguments(self, parser):
        parser.add_argument('--symbol', default='EUR/USD')
        parser.add_argument('--timeframe', choices=['1H', '4H', '15M', '1D'], default='1H')
        parser.add_argument('--config', default='{}', help='JSON BiasConfig overrides')

    def handle(self, *args, **options):
        try:
            config = BiasConfig(**json.loads(options['config']))
        except (ValueError, TypeError) as error:
            raise CommandError(str(error)) from error
        duration = timedelta(minutes={'1H': 60, '4H': 240, '15M': 15, '1D': 1440}[options['timeframe']])
        candles = list(Candle.objects.filter(instrument=options['symbol'], timeframe=options['timeframe'],
                                            opened_at__lte=timezone.now() - duration).order_by('opened_at'))
        v1, v2 = TimeframeBiasV1(options['timeframe']), MarketBiasV2(config)
        required = max(v1.required_history, config.er_fast + 1, config.er_slow + 1,
                       config.ema_period + config.slope_period, 2 * config.adx_period)
        if len(candles) < required:
            raise CommandError(f'At least {required} closed candles are required. Forward evaluation needs another 24.')
        results = []
        try:
            for index in range(required - 1, len(candles)):
                history = candles[:index + 1]
                row = v2.classify(history)
                row.update(symbol=options['symbol'], timeframe=options['timeframe'],
                           opened_at=candles[index].opened_at.isoformat(), bias_v1=v1.classify(history))
                row['agreement'] = row['bias_v1'] == row['bias_v2']
                row['forward_returns'] = {}
                for horizon in (12, 24):
                    if index + horizon < len(candles):
                        row['forward_returns'][horizon] = float(candles[index + horizon].close / candles[index].close - 1)
                results.append(row)
        except (ValueError, TypeError, AttributeError) as error:
            raise CommandError(f'Invalid candle data: {error}') from error
        summary = {}
        for version in ('bias_v1', 'bias_v2'):
            outcomes = {}
            for horizon in (12, 24):
                for label in ('BULLISH', 'BEARISH', 'SIDEWAYS', 'NEUTRAL'):
                    values = [r['forward_returns'][horizon] for r in results if r[version] == label and horizon in r['forward_returns']]
                    direction = -1 if label == 'BEARISH' else 1
                    outcomes[f'{label}_{horizon}'] = dict(count=len(values), mean_return=sum(values) / len(values) if values else None,
                        false_direction_rate=sum(v * direction <= 0 for v in values) / len(values) if values and label in ('BULLISH', 'BEARISH') else None)
            summary[version] = dict(frequency=dict(Counter(r[version] for r in results)),
                                    changes=sum(a[version] != b[version] for a, b in zip(results, results[1:])), outcomes=outcomes)
        summary['agreement_count'] = sum(r['agreement'] for r in results)
        summary['disagreement_count'] = len(results) - summary['agreement_count']
        summary['timestamp_gaps'] = sum(b.opened_at - a.opened_at != duration for a, b in zip(candles, candles[1:]))
        self.stdout.write(json.dumps(dict(version='2.0', config=asdict(config), summary=summary, observations=results), indent=2, allow_nan=False))
