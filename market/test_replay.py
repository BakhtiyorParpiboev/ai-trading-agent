from dataclasses import replace, asdict
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import Candle, ClockReading, DURATION_MS, Quote, utc_ms
from market.models import Proposal, ReplaySetup, Decision, Fill
from market.replay import step, review_state
from market.research import resolve, report
from market.setup_rules import partition, spread_gate, RESERVED
from market.test_scanner import snapshot, END

H = DURATION_MS["H1"]
DAY = 24 * H
PLAN = dict(validation_ms=END + 10 * DAY, test_ms=END + 20 * DAY)


def make(tf="H1", n=0, kind="range", short=False):
    d = snapshot()
    del d["line"]
    trigger = "H1" if tf == "H4" else tf
    now = END + n * DURATION_MS[trigger]
    cal = replace(d["calendar"], alignment_seconds={k: 0 for k in DURATION_MS})
    start = END - (10 if tf != "M15" else 12) * DURATION_MS[tf]
    spec = dict(tf=tf, start_ms=start, kind=kind, phase="development", plan=PLAN, session="London")
    if kind == "line":
        spec["direction"] = "SHORT" if short else "LONG"
    for period in ("M5", trigger, "H4", "D1"):
        rows = []
        for slot in cal.closed_slots(
            period,
            now,
            720
            if period == trigger and kind == "line"
            else 130
            if period == "H4"
            else 1
            if period == "M5"
            else 100,
        ):
            i = (slot.open_ms - END) // DURATION_MS[period]
            p = (
                (100 if tf == "H4" and period == "H4" else 200)
                + i * 0.5
                + (1.25 if i % 8 == 3 else -1.25 if i % 8 == 7 else 0)
                if period in ("H4", "D1")
                else 100
            )
            o, h, low, c, v = p, p + 2, p - 2, p + 1, 100
            if period == tf and slot.open_ms >= start:
                if kind == "line":
                    h = 120 if i == -10 else 115 if i == -5 else 102
                else:
                    o, c = 100, 101
                    h, low = (110 if i % 4 == 0 else 105), (90 if i % 4 == 2 else 95)
            if period == trigger and i >= 0:
                o, h, low, c, v = (109, 114, 108, 113, 140) if i in (0, 4) else (99, 102, 98, 100, 100)
            if short:
                o, h, low, c = 400 - o, 400 - low, 400 - h, 400 - c
            rows.append(Candle(slot.open_ms, o, h, low, c, v, slot.close_ms, slot.close_ms))
        d["candles"][period] = rows
    d.update(
        calendar=cal,
        clock=ClockReading(now, True, 0),
        quote=Quote(now, 110, 111),
        action="scan" if n else "freeze",
        spec=spec,
    )
    return d


class ReplayTests(TestCase):
    def test_new_instrument_replay(self):
        for symbol, label in (("BTCUSD", "BTC/USD"), ("SPX500", "SPX500")):
            for n in (0, 1):
                step(**dict(make(n=n, kind="line"), symbol=symbol))
            self.assertTrue(Proposal.objects.filter(instrument=label).exists())

    def test_range_retry_review_and_rearm(self):
        step(**make())
        a = step(**make(n=1))
        self.assertEqual(a, step(**make(n=1)))
        proposal = Proposal.objects.get()
        self.assertEqual(proposal.confirmation_status, "PENDING")
        Decision.objects.create(proposal=proposal, decided_at=proposal.proposed_at, action="WAIT")
        boundary = step(**make(n=2))
        self.assertEqual(boundary["status"], "COOLDOWN")
        self.assertEqual(boundary["context"]["previous_review"]["state"], "EXPIRED")
        self.assertEqual(step(**make(n=3))["status"], "ARMED")
        step(**make(n=4))
        b = step(**make(n=5))
        self.assertNotEqual(a["attempt_id"], b["attempt_id"])
        self.assertEqual(a["setup_id"], b["setup_id"])

    def test_active_position(self):
        step(**make())
        step(**make(n=1))
        p = Proposal.objects.get()
        d = Decision.objects.create(proposal=p, decided_at=p.proposed_at, action="TAKE")
        for leg, qty in [("ENTRY", 2), ("EXIT", 1), ("EXIT", 1)]:
            Fill.objects.create(decision=d, leg=leg, quantity=qty, price=1, filled_at=p.proposed_at)
            self.assertEqual(
                review_state(p, p.proposed_at), "COOLDOWN" if d.fills.count() == 3 else "MONITORING"
            )

    def test_m15_incomplete(self):
        for n in (0, 1):
            d = make("M15", n, short=True)
            del d["candles"]["D1"], d["candles"]["H4"]
            r = step(**d)
        self.assertIn("INCOMPLETE", r["context"]["D1"])
        self.assertEqual(Proposal.objects.get().direction, "SHORT")

    def test_h4_pre_range(self):
        d = make("H4", 1)
        # Change only the completed Daily context available at freeze and scan.
        f = make("H4")
        f["candles"]["D1"] = make("H4", short=True)["candles"]["D1"]
        step(**f)
        d["candles"]["D1"] = make("H4", 1, short=True)["candles"]["D1"]
        self.assertEqual(step(**d)["status"], "WAIT_STRUCTURE_CONFLICT")
        self.assertFalse(Proposal.objects.exists())

    def test_h4_uses_h1(self):
        step(**make("H4"))
        step(**make("H4", 1))
        self.assertEqual(Proposal.objects.get().trigger_timeframe, "1H")

    def test_line_both_directions(self):
        for short in (False, True):
            for n in (0, 1):
                d = make(n=n, kind="line", short=short)
                d["symbol"] = "XAUUSD" if short else "EURUSD"
                r = step(**d)
            self.assertEqual(r["context"]["volume"]["passes"], {"1.3": True, "1.5": False})
            self.assertGreater(r["displacement"], 0)
        self.assertEqual(Proposal.objects.count(), 2)

    def test_conflicts(self):
        step(**make())
        with self.assertRaises(ValueError):
            step(**make(n=2))
        d = make(n=1)
        d["candles"]["H1"][-3] = replace(d["candles"]["H1"][-3], tick_volume=200)
        with self.assertRaisesRegex(ValueError, "Revised"):
            step(**d)
        d = make(n=1)
        d["action"] = "invalidate"
        step(**d)
        self.assertEqual(ReplaySetup.objects.get().state, "INVALID")

    def test_command(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "x.json"
            for n in (0, 1):
                path.write_text(json.dumps(make(n=n), default=asdict))
                out = StringIO()
                call_command("scan_replay", str(path), stdout=out)
                self.assertIn("setup_id", json.loads(out.getvalue()))

    def test_spread(self):
        history = [Quote(END - i * DAY, 100, 101) for i in range(1, 21)]
        for ask, status in [(101.5, "NORMAL"), (102, "REVIEW"), (102.1, "BLOCK")]:
            self.assertEqual(spread_gate(Quote(END, 100, ask), history, "London", END)["status"], status)
        self.assertEqual(spread_gate(Quote(END, 100, 101), [], "London", END)["status"], "BLOCK_HISTORY")

    def test_exits(self):
        b = dict(start=0, end=10, low=90, high=110)
        self.assertEqual(resolve(100, 90, [b], True)["status"], "ambiguous")
        b["children"] = [
            dict(start=0, end=5, low=100, high=105),
            dict(start=5, end=10, low=90, high=110),
        ]
        self.assertEqual(resolve(100, 90, [b], True)["worst_r"], -0.25)
        b.update(complete_ticks=True, ticks=[[1, 110], [2, 90]])
        self.assertEqual(resolve(100, 90, [b], True)["worst_r"], 0.75)
        self.assertEqual(resolve(100, 110, [b], True)["best_r"], -1)

    def test_report(self):
        with self.assertRaises(ValueError):
            partition(END, END + 11 * DAY, PLAN)
        with self.assertRaises(ValueError):
            partition(*RESERVED, dict(validation_ms=RESERVED[1], test_ms=RESERVED[1] + 1))
        r = dict(
            id=1,
            start_ms=END,
            end_ms=END + H,
            setup="line",
            symbol="EURUSD",
            tf="H1",
            session="London",
            rvol=1.5,
            status="resolved",
            gross_r=2,
            cost_r=0.2,
            false_break=False,
        )
        result = report([r], PLAN)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["expectancy_r"], 1.8)

    def test_overlap_and_invalidated_replacement(self):
        step(**make())
        other = make()
        other["spec"]["start_ms"] += H
        with self.assertRaisesRegex(ValueError, "active range"):
            step(**other)

    def test_incomplete_context_cannot_enable_line(self):
        d = make(kind="line")
        del d["candles"]["D1"]
        with self.assertRaisesRegex(ValueError, "D1"):
            step(**d)

    def test_no_repainting_when_prior_volume_changes(self):
        step(**make(kind="line"))
        d = make(n=1, kind="line")
        rows = d["candles"]["H1"]
        rows[-25] = replace(rows[-25], tick_volume=500)
        with self.assertRaisesRegex(ValueError, "Revised historical"):
            step(**d)

    def test_stale_quote_does_not_hide_trigger(self):
        step(**make())
        d = make(n=1)
        d["quote"] = replace(d["quote"], source_ms=END)
        r = step(**d)
        self.assertTrue(r["context"]["stale_quote"])
        self.assertEqual(r["spread"]["status"], "BLOCK_QUOTE")

    def test_dst_sampling(self):
        from market.setup_rules import comparable

        target = utc_ms("2026-03-30T07:00Z")
        rows = [
            Candle(utc_ms(t), 1, 1, 1, 1, 100, 1, 1) for t in ("2026-03-27T07:00Z", "2026-03-27T08:00Z")
        ]
        self.assertEqual(comparable(rows, "London", target), [rows[1]])

    def test_pivot_tie_and_invalid_range(self):
        d = make(kind="line")
        rows = d["candles"]["H1"]
        rows[-11] = replace(rows[-11], high=120)
        with self.assertRaisesRegex(ValueError, "origin"):
            step(**d)
        d = make()
        d["spec"]["start_ms"] = END - 7 * H
        with self.assertRaisesRegex(ValueError, "age"):
            step(**d)

    def test_no_reviewed_holdout(self):
        d = make()
        d["spec"].update(
            plan=dict(validation_ms=END - 30 * DAY, test_ms=END - 20 * DAY), phase="test", reviewed=True
        )
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            step(**d)

    def test_manual_preflight_requires_comparable_spreads(self):
        from unittest.mock import patch
        from scripts import validate_ctrader_feed as cli
        from market.data_validation import MarketDataValidator, utc_label

        d = make()
        args = [
            "preflight",
            "--calendar",
            "unused",
            "--symbol",
            "EURUSD",
            "--timeframe",
            "H1",
            "--entry-preflight",
            utc_label(END - H),
        ]
        with (
            TemporaryDirectory() as folder,
            patch.object(
                cli, "read_config", return_value=MarketDataValidator({"EURUSD": d["calendar"]})
            ),
            patch.object(cli, "SystemClock", return_value=lambda: d["clock"]),
            patch.object(cli, "CTraderFeed") as feed,
        ):
            feed.return_value.read.return_value = {
                cli.Series("EURUSD", "H1"): dict(quote=asdict(d["quote"]))
            }
            path = Path(folder) / "quotes.json"
            path.write_text(
                json.dumps(
                    dict(
                        symbol="EURUSD",
                        environment="demo",
                        session="London",
                        quotes=[asdict(Quote(END - i * DAY, 100, 101)) for i in range(1, 21)],
                    )
                )
            )
            for extra, passed in [([], False), (["--spread-history", str(path)], True)]:
                with (
                    patch("sys.argv", args + extra),
                    patch("sys.stdout", new_callable=StringIO) as stream,
                ):
                    self.assertEqual(cli.main(), int(not passed))
                    self.assertEqual(json.loads(stream.getvalue())["preflight_passed"], passed)

    def test_frozen_directional_target(self):
        bars = [dict(start=0, end=1, low=95, high=110)]
        self.assertEqual(resolve(100, 90, bars, target=120)["status"], "unresolved")
        bars.append(dict(start=1, end=2, low=105, high=120))
        self.assertEqual(resolve(100, 90, bars, target=120)["best_r"], 2)
