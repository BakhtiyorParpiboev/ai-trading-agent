from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = 'Load synthetic candles, trade proposals, decisions, and fills for local development.'
    requires_migrations_checks = True

    @transaction.atomic
    def handle(self, *args, **options):
        call_command('load_sample_candles', stdout=self.stdout)
        call_command(
            'loaddata',
            'market_demo_journal',
            app_label='market',
            stdout=self.stdout,
            verbosity=options['verbosity'],
        )
