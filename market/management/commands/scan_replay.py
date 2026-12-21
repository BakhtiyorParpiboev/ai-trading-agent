import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.data_validation import Calendar, Candle, ClockReading, Quote, Session
from market.replay import step
from market.scanner import FrozenLine, scan_replay


class Command(BaseCommand):
    help = "Scan a single cTrader replay snapshot and journal pending continuation or range proposals."

    def add_arguments(self, parser):
        parser.add_argument("snapshot", type=Path)

    def handle(self, snapshot, **options):
        try:
            data = json.loads(Path(snapshot).read_text())
            calendar = data["calendar"]
            calendar["sessions"] = tuple(Session(**s) for s in calendar["sessions"])
            data["calendar"] = Calendar(**calendar)
            if "line" in data:
                data["line"] = FrozenLine(**data["line"])
            data["clock"] = ClockReading(**data["clock"])
            data["quote"] = Quote(**data["quote"])
            data["candles"] = {
                tf: [Candle(**{"tick_volume": None, **row}) for row in rows]
                for tf, rows in data["candles"].items()
            }
            if "spec" in data:
                data["spreads"] = [Quote(**q) for q in data.get("spreads", [])]
                return json.dumps(step(**data), sort_keys=True)
            reason, proposal = scan_replay(**data)
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError, AttributeError) as exc:
            raise CommandError(f"Replay blocked: {exc}") from exc
        if proposal and any(s["status"] == "STALE_QUOTE" for s in proposal.evidence["series"].values()):
            self.stderr.write(
                "STALE_QUOTE in stored evidence. Review only. Fresh entry preflight required."
            )
        self.stdout.write(f"{reason} {proposal.pk if proposal else ''}".rstrip())
