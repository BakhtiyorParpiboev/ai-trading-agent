"""Read-only cTrader H1 candidate watcher."""

import json
import time
from contextlib import closing
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.data_validation import Candle, DURATION_MS, Quote, Status, Thresholds, utc_ms
from market.live_scanner import LOOKBACKS, process
from market.news_gate import assess_news, read_news
from scripts.validate_ctrader_feed import CTraderFeed, Series, SystemClock, read_config


def poll(feed, clock, calendar, settings, news_path, news_max_age_s, *, evaluate=process, lookbacks=LOOKBACKS):
    symbol = settings["symbol"]
    now = clock()
    payload, connected = {}, True
    if now.synchronized and calendar.session_at(now.now_ms):
        plans = []
        for timeframe, count in lookbacks.items():
            slots = calendar.closed_slots(timeframe, now.now_ms, count)
            if len(slots) == count:
                plans.append(dict(symbol=symbol, timeframe=timeframe, from_ms=slots[0].open_ms,
                                  count=count + 2, quote_only=False))
        try:
            payload = feed.read(plans) if plans else {}
        except ConnectionError:
            connected = False
    candles, issues = {}, {}
    for series, row in payload.items():
        if row.get("error"):
            issues[series.timeframe] = row["error"]
        candles[series.timeframe] = [
            Candle(**{"tick_volume": None, **bar}) for bar in row.get("candles", ())
        ]
    paired_quote = payload.get(Series(symbol, "H1"), {}).get("quote")
    now = clock()
    news = assess_news(read_news(news_path), symbol, now.now_ms, news_max_age_s)
    result = evaluate(calendar=calendar, clock=now, quote=Quote(**paired_quote) if paired_quote else None,
                     candles=candles, connected=connected, news=news, **settings)
    if issues:
        result["feed_errors"] = issues
    return result


def next_poll_seconds(state, calendar, clock):
    if not clock.synchronized or state["status"] not in ("WAIT", "WAIT_NEXT_CLOSE", "DATA_BLOCKED"):
        return 5
    now = clock.now_ms
    active = calendar.session_at(now)
    if active is None:
        next_open = next((row.open_ms for row in calendar.sessions if row.open_ms > now), None)
        return min(60, (next_open - now) / 1000) if next_open is not None else 60
    if state["status"] == "DATA_BLOCKED" and any(
        item["status"] != Status.MARKET_CLOSED for item in state["failures"].values()
    ):
        return 5
    period = DURATION_MS["H1"]
    alignment = calendar.alignment_seconds["H1"] * 1000
    end = min((now - alignment) // period * period + alignment + period, active.close_ms)
    return min(60, max(0.1, (end - now) / 1000))


class Command(BaseCommand):
    help = "Freeze or watch one H1 continuation setup through the read-only cTrader feed."

    def add_arguments(self, parser):
        parser.add_argument("--setup", required=True, type=Path)
        parser.add_argument("--calendar", required=True, type=Path)
        parser.add_argument("--live", action="store_true")
        parser.add_argument("--news-calendar", type=Path)
        parser.add_argument("--news-max-age-s", type=int)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--freeze", action="store_true")
        mode.add_argument("--once", action="store_true")

    def handle(self, setup, calendar, live, news_calendar, news_max_age_s, freeze, once, **options):
        if news_calendar and (news_max_age_s is None or news_max_age_s <= 0):
            raise CommandError("Set a positive --news-max-age-s with --news-calendar.")
        if not news_calendar and news_max_age_s is not None:
            raise CommandError("--news-max-age-s requires --news-calendar.")
        environment = "live" if live else "demo"
        try:
            config = json.loads(setup.read_text())
            symbol = config["symbol"]
            feed_id = config["feed_id"].strip()
            if not feed_id:
                raise ValueError("Set a stable, non-secret feed_id for the account and broker.")
            validator = read_config(calendar, environment)
            if not set(LOOKBACKS) <= validator.calendars[symbol].alignment_seconds.keys():
                raise ValueError("The verified calendar must align M5, H1, H4 and D1.")
            settings = dict(symbol=symbol, feed=f"cTrader/{environment}/{feed_id}",
                            direction=config["direction"], session=config["session"],
                            origin_ms=utc_ms(config["origin_utc"]), action="freeze" if freeze else "scan",
                            context_limits={tf: Thresholds(**value) for tf, value in config["context_limits"].items()})
            marker = None
            clock = SystemClock()
            with closing(CTraderFeed(environment, [symbol])) as feed:
                while True:
                    state = poll(feed, clock, validator.calendars[symbol], settings,
                                 news_calendar, news_max_age_s or 1)
                    current = (state["status"], state.get("signal_utc"), state.get("candidate_id"),
                               state.get("failures"), state.get("feed_errors"),
                               [(gap["timeframe"], gap["candles"]) for gap in state.get("volume_evidence", ())],
                               state.get("current_context", {}).get("stale_quote"),
                               state.get("current_news", {}).get("status"))
                    if current != marker:
                        self.stdout.write(json.dumps(state, allow_nan=False))
                        self.stdout.flush()
                        marker = current
                    if freeze or once or state["status"] in (
                        "pending review", "recorded without review", "existing candidate", "CONSUMED", "INVALID", "MISSED_FIRST_BREAK",
                        "FREEZE_REQUIRED", "REVISED_HISTORY", "HISTORY_GAP",
                    ):
                        return
                    time.sleep(next_poll_seconds(state, validator.calendars[symbol], clock()))
        except KeyboardInterrupt:
            return
        except (KeyError, ValueError, TypeError, OSError, ArithmeticError) as exc:
            raise CommandError(f"Candidate watcher blocked: {exc}") from exc
