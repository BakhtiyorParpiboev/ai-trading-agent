"""Read-only diagnostic entry point for the opt-in anchor experiment."""
import json
from dataclasses import replace
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from market.models import Candle
from market.trendline_anchor import AnchorConfig, DURATIONS, TrendlineAnchorV1


class Command(BaseCommand):
    help = 'Print experimental anchor diagnostics from stored candles.'

    def add_arguments(self, parser):
        parser.add_argument('--symbol', default='EUR/USD')
        parser.add_argument('--timeframe', choices=list(DURATIONS), default='1H')
        parser.add_argument('--enabled', action='store_true')
        parser.add_argument('--as-of', help='ISO timestamp with timezone for historical replay')
        parser.add_argument('--config', default='{}', help='JSON AnchorConfig overrides')

    def handle(self, *args, **options):
        try:
            config = AnchorConfig(**json.loads(options['config']))
            config = replace(config, enabled=options['enabled'])
            as_of = datetime.fromisoformat(options['as_of']) if options['as_of'] else timezone.now()
            candles = []
            if config.enabled:
                candles = Candle.objects.filter(instrument=options['symbol'], timeframe=options['timeframe'],
                                                opened_at__lte=as_of).order_by('opened_at')
            result = TrendlineAnchorV1(config).analyze(candles, symbol=options['symbol'],
                                                      timeframe=options['timeframe'], as_of=as_of)
        except (ValueError, TypeError, AttributeError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(json.dumps(result, indent=2, allow_nan=False))
