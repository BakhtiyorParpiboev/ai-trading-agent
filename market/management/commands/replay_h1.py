import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from market.historical_replay import replay_history


class Command(BaseCommand):
    help = "Replay automatic H1 discovery over a historical JSON fixture without saving signals."

    def add_arguments(self, parser):
        parser.add_argument("fixture", type=Path)

    def handle(self, fixture, **options):
        try:
            result = replay_history(json.loads(fixture.read_text()))
            return json.dumps(result, sort_keys=True, allow_nan=False)
        except (ValueError, TypeError, KeyError, OSError, ArithmeticError, AttributeError) as exc:
            raise CommandError(f"Historical replay blocked: {exc}") from exc
