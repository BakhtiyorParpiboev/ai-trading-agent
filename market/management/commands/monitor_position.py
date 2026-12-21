"""Read-only quote monitoring for manually journaled entries."""

from contextlib import closing
from pathlib import Path
import json
import time
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from market.data_validation import Quote
from market.models import Decision, PositionMonitor
from market.position_monitor import monitor_view, observe
from scripts.validate_ctrader_feed import CTraderFeed, Series, SystemClock, read_config


class Command(BaseCommand):
    help = "Observe frozen exit levels and show manual handoff for an unavailable feed or worker."

    def add_arguments(self, parser):
        parser.add_argument("decision_id", type=UUID)
        parser.add_argument("--heartbeat-timeout-s", type=int, required=True)
        parser.add_argument("--max-quote-age-s", type=int)
        parser.add_argument("--feed-id")
        parser.add_argument("--calendar", type=Path)
        parser.add_argument("--live", action="store_true")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--status", action="store_true")
        mode.add_argument("--watch", action="store_true")
        mode.add_argument("--resume", action="store_true",
                          help="Acknowledge the handoff after reconciling actual fills.")

    def handle(self, decision_id, heartbeat_timeout_s, max_quote_age_s, feed_id, calendar,
               live, status, watch, resume, **options):
        if heartbeat_timeout_s <= 0:
            raise CommandError("The heartbeat timeout must be positive.")
        clock = SystemClock()
        environment = "live" if live else "demo"
        try:
            if status:
                state = PositionMonitor.objects.get(pk=decision_id)
                return json.dumps(monitor_view(state, clock().now_ms, heartbeat_timeout_s))
            if not (feed_id and feed_id.strip() and calendar and max_quote_age_s and max_quote_age_s > 0):
                raise ValueError("Set --feed-id, --calendar, and a positive --max-quote-age-s.")
            decision = Decision.objects.select_related("proposal").get(pk=decision_id)
            symbol = decision.proposal.instrument.replace("/", "")
            timeframe = {"5M": "M5", "15M": "M15", "1H": "H1"}[decision.proposal.trigger_timeframe]
            session_calendar = read_config(calendar, environment).calendars[symbol]
            marker = None
            with closing(CTraderFeed(environment, [symbol])) as feed:
                while True:
                    quote = None
                    if session_calendar.session_at(clock().now_ms):
                        try:
                            item = feed.read([dict(symbol=symbol, timeframe=timeframe, quote_only=True)])
                            pair = item.get(Series(symbol, timeframe), {}).get("quote")
                            quote = Quote(**pair) if pair else None
                        except (ConnectionError, TypeError):
                            pass
                    result = observe(
                        decision_id, clock(), quote, feed=f"cTrader/{environment}/{feed_id.strip()}",
                        max_quote_age_s=max_quote_age_s, heartbeat_timeout_s=heartbeat_timeout_s, resume=resume,
                    )
                    current = (result["status"], result["handoff_reason"], result["touches"], result["remaining"])
                    if marker != current:
                        self.stdout.write(json.dumps(result))
                        self.stdout.flush()
                        marker = current
                    if not watch or result["status"] == "CLOSED":
                        return
                    time.sleep(min(1, heartbeat_timeout_s / 2))
        except KeyboardInterrupt:
            return
        except (Decision.DoesNotExist, PositionMonitor.DoesNotExist, KeyError,
                ValueError, TypeError, OSError, ArithmeticError) as exc:
            raise CommandError(f"Position monitor blocked: {exc}") from exc
