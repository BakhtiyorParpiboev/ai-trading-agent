"""One repeatable H1 and M15 demo scan for the watchlist."""
from contextlib import closing
from datetime import datetime, timedelta
import json
import subprocess
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone as django_time

from market.auto_h1 import discover
from market import auto_m15
from market.live_scanner import LOOKBACKS
from market.instruments import INSTRUMENTS
from market.data_validation import Calendar, Session, Thresholds, utc_ms
from market.management.commands.watch_candidates import poll
from market.models import SetupNotification
from market.setup_notifications import publish_for_setup
from market.telegram_notify import TelegramError, credentials, deliver_notification
from scripts.validate_ctrader_feed import ROOT, CTraderFeed, SystemClock, read_config

CONFIG = ROOT / "config/demo"
SYMBOLS = tuple(INSTRUMENTS)
COMBINED = {**LOOKBACKS, "M15": auto_m15.LOOKBACKS["M15"]}


def scan_both(**inputs):
    # One broker snapshot, independent validation and transactions per timeframe.
    results = {}
    for tf, scanner in (("M15", auto_m15.discover), ("H1", discover)):
        try:
            results[tf] = scanner(**inputs)
        except (ValueError, KeyError, ArithmeticError, TypeError) as exc:
            results[tf] = dict(status="DATA_BLOCKED", reason=str(exc))
    return dict(symbol=inputs["symbol"], scans=results)



def extend_calendar(calendar, metadata, now):
    """Keep historical sessions and extend only a matching broker week."""
    if metadata.get("holiday"):
        raise ValueError("Broker holiday entries need calendar review.")
    zone = ZoneInfo(metadata["scheduleTimeZone"])
    local = datetime.fromtimestamp(calendar.verified_until_ms / 1000, zone)
    sunday = local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=(local.weekday()+1)%7)
    sessions = list(calendar.sessions)
    def week(start):
        for item in metadata["schedule"]:
            a, b = (utc_ms((start + timedelta(seconds=item[k])).isoformat())
                    for k in ("startSecond", "endSecond"))
            yield Session(a, b, "regular")
    previous = list(week(sunday - timedelta(days=7)))
    if not previous or not all(row in sessions for row in previous):
        raise ValueError("Broker schedule changed. Review calendar.")
    until = now + 8 * 86400000
    while sunday.timestamp() * 1000 < until:
        for row in week(sunday):
            if row.open_ms >= calendar.verified_until_ms:
                sessions.append(row)
        sunday += timedelta(days=7)
    return Calendar(calendar.verified_from_ms, sessions[-1].close_ms, tuple(sessions),
                    calendar.alignment_seconds, calendar.alignment_timezones)


class Command(BaseCommand):
    help = "Scan both directions on Spotware demo and publish local review notices."

    def add_arguments(self, parser):
        parser.add_argument("--telegram", action="store_true",
                            help="Forward new demo review notices to the configured Telegram chat.")

    def publish_reviews(self, telegram):
        due = SetupNotification.objects.filter(
            status=SetupNotification.Status.PENDING, due_at__lte=django_time.now(),
            proposal__evidence__source__feed="cTrader/demo/spotware-demo",
            proposal__evidence__source__symbol__in=SYMBOLS)
        for pk in due.order_by("proposal_id").values_list("proposal_id", flat=True).distinct():
            for notice in publish_for_setup(pk):
                self.stdout.write(json.dumps(notice))
                if telegram:
                    try:
                        result = deliver_notification(dict(
                            notice, message="DEMO " + notice["trigger_timeframe"] + " • " + notice["message"]))
                    except TelegramError:
                        self.stderr.write(f"Telegram delivery failed for {notice['notification_id']}")
                    else:
                        self.stdout.write(json.dumps(dict(telegram_message_id=result.get("message_id"),
                                                          notification_id=notice["notification_id"])))

    def handle(self, telegram=False, **options):
        if telegram:
            credentials()
            self.stdout.write("Telegram forwarding enabled for Spotware demo H1 and M15")
        self.publish_reviews(telegram)
        calendars = read_config(CONFIG / "broker-calendar.json", "demo").calendars
        cmd = ["node", "scripts/ctrader_feed.mjs", "--demo", "--symbol-schedule"]
        for symbol in SYMBOLS:
            cmd.extend(["--symbol", symbol])
        response = json.loads(subprocess.check_output(cmd, cwd=ROOT, timeout=60))
        if response["broker"] != "Spotware" or response["environment"] != "demo":
            raise CommandError("Expected Spotware demo.")
        meta = {item["symbolName"]: item for item in response["symbols"]}
        clock = SystemClock()
        errors = []
        with closing(CTraderFeed("demo", SYMBOLS)) as feed:
            for symbol in SYMBOLS:
                try:
                    cfg = json.loads((CONFIG / symbol / "setup.json").read_text())
                    if cfg["symbol"] != symbol or cfg["feed_id"] != "spotware-demo":
                        raise ValueError("Unexpected demo profile.")
                    calendar = extend_calendar(calendars[symbol], meta[symbol], clock().now_ms)
                    settings = dict(symbol=symbol, feed="cTrader/demo/spotware-demo", session=cfg["session"],
                                    context_limits={k: Thresholds(**v) for k, v in cfg["context_limits"].items()})
                    result = poll(feed, clock, calendar, settings, None, 1, evaluate=scan_both,
                                  lookbacks=COMBINED)
                    self.stdout.write(json.dumps(result))
                    self.publish_reviews(telegram)
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    errors.append(f"{symbol}: {exc}")
        if errors:
            raise CommandError(", ".join(errors))
