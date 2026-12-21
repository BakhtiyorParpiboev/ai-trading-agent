import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from market.demo_risk import evaluate_demo_risk


class Command(BaseCommand):
    help = "Evaluate a demo risk snapshot at an explicit UTC millisecond cutoff."

    def add_arguments(self, parser):
        parser.add_argument("snapshot", type=Path)
        parser.add_argument("--limits", required=True, type=Path)
        parser.add_argument("--now-ms", required=True, type=int)

    def handle(self, snapshot, limits, now_ms, **options):
        try:
            result = evaluate_demo_risk(
                json.loads(snapshot.read_text(), parse_float=str, parse_constant=str),
                json.loads(limits.read_text(), parse_float=str, parse_constant=str),
                now_ms,
            )
            return json.dumps(result, sort_keys=True, allow_nan=False)
        except (OSError, ValueError) as exc:
            raise CommandError(f"Risk check blocked: {exc}") from exc
