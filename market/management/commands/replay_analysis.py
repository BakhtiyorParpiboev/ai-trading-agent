import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from market.research import report, resolve


class Command(BaseCommand):
    help = "Resolve a post-entry window or summarize labeled replay outcomes."

    def add_arguments(self, parser):
        parser.add_argument("method", choices=["resolve", "report"])
        parser.add_argument("input", type=Path)

    def handle(self, method, input, **options):
        try:
            return json.dumps(
                {"resolve": resolve, "report": report}[method](**json.loads(input.read_text()))
            )
        except (ValueError, TypeError, KeyError, ArithmeticError, OSError) as exc:
            raise CommandError(str(exc)) from exc
