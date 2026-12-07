from datetime import datetime, timezone
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from market.models import Candle


class Command(BaseCommand):
    help = 'Load three synthetic EUR/USD candles for local development.'

    @transaction.atomic
    def handle(self, *args, **options):
        samples = [
            (0, '1.08000', '1.08050', '1.07980', '1.08030'),
            (15, '1.08030', '1.08060', '1.08010', '1.08020'),
            (30, '1.08020', '1.08040', '1.07990', '1.08000'),
        ]
        created_count = 0
        for minute, open_price, high, low, close in samples:
            _, created = Candle.objects.get_or_create(
                instrument='EUR/USD',
                timeframe=Candle.Timeframe.M15,
                opened_at=datetime(2026, 11, 13, 9, minute, tzinfo=timezone.utc),
                defaults={
                    'open': Decimal(open_price),
                    'high': Decimal(high),
                    'low': Decimal(low),
                    'close': Decimal(close),
                },
            )
            created_count += int(created)
        self.stdout.write(f'Created {created_count} of {len(samples)} synthetic candles.')
