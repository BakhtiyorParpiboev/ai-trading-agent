from dataclasses import asdict, replace
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import ClockReading, DEFAULTS, Quote, utc_label
from market.live_scanner import process
from market.models import Decision, Fill, PositionMonitor, Proposal, ReplaySetup
from market.news_gate import EVENTS, HOUR, assess_news
from market.position_monitor import monitor_view, observe
from market.replay import step
from market.test_replay import END, make
from scripts.validate_ctrader_feed import Series

FEED = "cTrader/demo/fixture"


def candidate_inputs(n=0, **changes):
    d = make(n=n, kind="line")
    inputs = {key: d[key] for key in ("symbol", "calendar", "clock", "quote", "candles", "action")}
    inputs.update(feed=FEED, context_limits=dict(H4=DEFAULTS["H1"], D1=DEFAULTS["H1"]),
                  direction="LONG", session="London", origin_ms=d["spec"]["start_ms"],
                  news=dict(status="NEWS UNKNOWN"))
    return dict(inputs, **changes)


def calendar_snapshot(now=END, symbol="EURUSD"):
    return {
        "version": "fixture/1",
        "verified_at": utc_label(now),
        "coverage": {
            kind: dict(source=f"https://{domain}/schedule", **{
                "from": utc_label(now - HOUR), "until": utc_label(now + 24 * HOUR),
            })
            for kind, (domain, symbols) in EVENTS.items() if symbol in symbols
        },
        "events": [],
    }


class LiveCandidateTests(TestCase):
    def test_new_symbols_have_independent_signals_and_notifications(self):
        for symbol, label in (("BTCUSD", "BTC/USD"), ("SPX500", "SPX500")):
            with self.subTest(symbol=symbol):
                news = assess_news(calendar_snapshot(symbol=symbol), symbol, END, 60)
                self.assertEqual(news["status"], "NEWS CLEAR")
                process(**candidate_inputs(symbol=symbol))
                data = candidate_inputs(n=1, symbol=symbol)
                result = process(**data)
                self.assertEqual(result["status"], "pending review")
                self.assertFalse(result["entry_authorized"])
                self.assertEqual(process(**data)["candidate_id"], result["candidate_id"])
                proposal = Proposal.objects.get(instrument=label)
                self.assertEqual(proposal.setup_notifications.count(), 3)
                self.assertEqual(proposal.evidence["source"]["symbol"], symbol)
        self.assertEqual(Proposal.objects.count(), 2)

    def test_exact_missing_volume_and_invalid_volume_are_separate(self):
        d = candidate_inputs()
        for timeframe, invalid in (("H4", None), ("D1", 0)):
            d["candles"][timeframe][-1] = replace(d["candles"][timeframe][-1], tick_volume=invalid)
        result = process(**d)
        self.assertEqual(result["status"], "DATA_BLOCKED")
        h4, daily = result["volume_evidence"]
        self.assertEqual(h4["feed"], FEED)
        self.assertEqual(h4["symbol"], "EURUSD")
        self.assertEqual(h4["field"], "tick_volume")
        self.assertEqual(h4["candles"][0]["reason"], "MISSING_TICK_VOLUME")
        self.assertEqual(h4["candles"][0]["open_utc"], utc_label(d["candles"]["H4"][-1].open_ms))
        self.assertEqual(daily["candles"][0]["reason"], "INVALID_TICK_VOLUME")
        self.assertEqual(daily["candles"][0]["reported_value"], 0)
        self.assertFalse(ReplaySetup.objects.exists())
        d["candles"]["H4"] = []
        result = process(**d)
        self.assertIn("H4", result["failures"])
        self.assertEqual([row["timeframe"] for row in result["volume_evidence"]], ["D1"])

    def test_freeze_signal_rerun_cross_configuration_and_stale_quote(self):
        original = process(**candidate_inputs())
        process(**candidate_inputs(session="New York"))
        d = candidate_inputs(n=1, news=dict(status="NEWS BLOCKED"))
        d["quote"] = replace(d["quote"], source_ms=d["clock"].now_ms - 20_000)
        first = process(**d)
        self.assertEqual(first["status"], "pending review")
        self.assertTrue(first["context"]["stale_quote"])
        self.assertEqual(first["context"]["news"]["status"], "NEWS BLOCKED")
        self.assertFalse(first["entry_authorized"])
        self.assertEqual(process(**d)["candidate_id"], first["candidate_id"])
        same_trigger = process(**dict(d, session="New York"))
        self.assertEqual(same_trigger["status"], "existing candidate")
        self.assertEqual(same_trigger["candidate_id"], first["candidate_id"])
        proposal = Proposal.objects.get()
        self.assertEqual(proposal.evidence["setup_id"], original["setup_id"])
        self.assertEqual(proposal.evidence["spec"]["session"], "London")

    def test_late_restart_does_not_publish_a_missed_break(self):
        process(**candidate_inputs())
        result = process(**candidate_inputs(n=2))
        self.assertEqual(result["status"], "MISSED_FIRST_BREAK")
        self.assertFalse(Proposal.objects.exists())

    def test_local_range_keeps_optional_volume_evidence_in_pending_proposal(self):
        for n in (0, 1):
            data = make(tf="M15", n=n)
            data["candles"]["D1"][-1] = replace(data["candles"]["D1"][-1], tick_volume=None)
            result = step(**data)
        self.assertEqual(result["context"]["volume_evidence"][0]["timeframe"], "D1")
        self.assertFalse(result["context"]["volume_evidence"][0]["required"])
        self.assertEqual(Proposal.objects.get().evidence["context"]["volume_evidence"],
                         result["context"]["volume_evidence"])

    def test_command_with_mock_c_trader_freeze_scan_and_repeat(self):
        with TemporaryDirectory() as folder:
            setup = Path(folder, "setup.json")
            setup.write_text(json.dumps({
                "symbol": "EURUSD", "feed_id": "fixture", "direction": "LONG",
                "session": "London", "origin_utc": utc_label(candidate_inputs()["origin_ms"]),
                "context_limits": {tf: asdict(DEFAULTS["H1"]) for tf in ("H4", "D1")},
            }))
            for n, flag in [(0, "--freeze"), (1, "--once"), (1, "--once")]:
                d = candidate_inputs(n=n)
                with (
                    patch("market.management.commands.watch_candidates.read_config") as config,
                    patch("market.management.commands.watch_candidates.CTraderFeed") as feed,
                    patch("market.management.commands.watch_candidates.SystemClock", return_value=lambda: d["clock"]),
                    patch("sys.stdout") as output,
                ):
                    config.return_value.calendars = {"EURUSD": d["calendar"]}
                    feed.return_value.read.return_value = {
                        Series("EURUSD", tf): {"candles": [asdict(c) for c in rows], "quote": asdict(d["quote"])}
                        for tf, rows in d["candles"].items()
                    }
                    call_command("watch_candidates", "--setup", str(setup), "--calendar", str(setup), flag,
                                 stdout=output)
                    plan = feed.return_value.read.call_args.args[0]
                    self.assertIn("D1", [row["timeframe"] for row in plan])
        self.assertEqual(Proposal.objects.count(), 1)


class NewsGateTests(TestCase):
    def test_four_hour_boundary_release_and_overlapping_events(self):
        data = calendar_snapshot()
        cpi = dict(id="cpi-1", kind="CPI", source="https://www.bls.gov/schedule",
                   scheduled_at=utc_label(END + 4 * HOUR))
        nfp = dict(cpi, id="nfp-2", kind="NFP", scheduled_at=utc_label(END + 5 * HOUR))
        data["events"] = [cpi, nfp]
        first = assess_news(data, "EURUSD", END, 36_000)
        self.assertEqual(first["status"], "NEWS BLOCKED")
        self.assertTrue(first["events"][0]["scheduled_seoul"].endswith("+09:00"))
        self.assertEqual([row["id"] for row in first["blocking"]], ["cpi-1"])
        later = assess_news(data, "EURUSD", END + 4 * HOUR, 36_000)
        self.assertEqual([row["id"] for row in later["blocking"]], ["nfp-2"])
        nfp["status"] = "cancelled"
        self.assertEqual(assess_news(data, "EURUSD", END + 4 * HOUR, 36_000)["status"], "NEWS CLEAR")

    def test_missing_stale_wrong_source_and_instrument_mapping(self):
        self.assertEqual(assess_news(None, "EURUSD", END, 30)["status"], "NEWS UNKNOWN")
        data = calendar_snapshot(symbol="XAUUSD")
        data["events"] = [dict(id="ecb", kind="ECB_DECISION", source="https://www.ecb.europa.eu/calendar",
                               scheduled_at=utc_label(END + HOUR))]
        self.assertEqual(assess_news(data, "XAUUSD", END, 30)["status"], "NEWS CLEAR")
        self.assertEqual(assess_news(data, "XAUUSD", END + 31_000, 30)["status"], "NEWS UNKNOWN")
        data["events"] += [dict(id="nfp", kind="NFP", source="https://bls.gov.invalid")]
        self.assertIn("NFP", assess_news(data, "XAUUSD", END, 30)["unverified"])


class PositionMonitorTests(TestCase):
    def test_partial_exit_and_handoff_after_outage_and_worker_expiry(self):
        start = datetime.fromisoformat(utc_label(END))
        proposal = Proposal.objects.create(
            instrument="EUR/USD", direction="LONG", entry_price=100, stop_loss=90,
            take_profit_1=105, take_profit_2=110, proposed_at=start,
        )
        decision = Decision.objects.create(proposal=proposal, action=Decision.Action.TAKE, decided_at=start)
        Fill.objects.create(decision=decision, leg=Fill.Leg.ENTRY, price=100, quantity=Decimal("2"),
                            filled_at=start)

        def check(ms, bid=None, resume=False):
            quote = Quote(END + ms, bid, bid + 1) if bid is not None else None
            return observe(decision.pk, ClockReading(END + ms, True, 0), quote, feed=FEED,
                           max_quote_age_s=5, heartbeat_timeout_s=10, resume=resume)

        self.assertIn("tp1", check(0, 106)["touches"])
        self.assertFalse(Fill.objects.filter(leg=Fill.Leg.EXIT).exists())
        Fill.objects.create(decision=decision, leg=Fill.Leg.EXIT, price=105, quantity=Decimal("1"), filled_at=start)
        self.assertEqual(check(1000)["status"], "HUMAN")
        self.assertEqual(check(2000, 111)["status"], "HUMAN")
        recovered = check(3000, 111, resume=True)
        self.assertEqual(recovered["status"], "TRACKING")
        self.assertEqual(Decimal(recovered["remaining"]), 1)
        self.assertIn("tp2", recovered["touches"])
        state = PositionMonitor.objects.get()
        self.assertEqual(monitor_view(state, END + 13_000, 10)["handoff_reason"], "MONITOR_HEARTBEAT_EXPIRED")
        self.assertEqual(check(13_000, 111)["status"], "HUMAN")
        Fill.objects.create(decision=decision, leg=Fill.Leg.EXIT, price=110, quantity=Decimal("1"), filled_at=start)
        self.assertEqual(check(14_000)["status"], "CLOSED")
