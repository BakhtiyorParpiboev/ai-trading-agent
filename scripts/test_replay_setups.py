import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from market.research import report
from market.setup_rules import RESERVED, UNSEEN, partition, risk_budget
from scripts import replay_setups as r

H = r.H


def bars(n):
    return [r.Bar(i*H, 100, 101, 99, 100, 10, (i+1)*H) for i in range(n)]


class ReplayTests(unittest.TestCase):
    def test_no_future_members(self):
        h = bars(72)
        cal = r.Calendar(0, 72*H, (r.Session(0, 72*H, "a"),), dict(H1=0, H4=0, D1=0))
        changed = h[:34] + [replace(b, high=2000) for b in h[34:]]
        for tf, close in [("H4", 32), ("D1", 24)]:
            before = r.completed(r.aggregate(h, tf, cal), 34*H)
            self.assertEqual(before[-1].close_ms, close*H)
            self.assertEqual(before, r.completed(r.aggregate(changed, tf, cal), 34*H))
        self.assertEqual(r.completed(r.aggregate(h, "H4", cal), 12*H)[-1].open_ms, 8*H)

    def test_broker_close_and_gap(self):
        cal = r.Calendar(0, 24*H, (r.Session(0, 10*H, "short"),), dict(H1=0,H4=0,D1=0))
        self.assertEqual(r.aggregate(bars(10), "H4", cal)[-1].close_ms, 10*H)
        self.assertFalse(r.aggregate(bars(9), "D1", cal)[0].complete)

    def test_native_grid_and_conservative_closes(self):
        for date, hour in [("2026-02-09", 22), ("2026-07-06", 21)]:
            start = r.utc_ms(f"{date}T{hour}:00Z")
            h1 = [replace(b, open_ms=b.open_ms+start, close_ms=b.close_ms+start) for b in bars(12)]
            cal = r.Calendar(start, start+12*H, (r.Session(start, start+12*H, "a"),), dict(H1=0))
            row = dict(openedAtUtc=f"{date}T{hour}:00Z", open=100, high=101, low=99, close=100, tickVolume=40)
            native, coverage = r.native_context(h1, cal, [row], "H4")
            self.assertEqual(coverage, {"matched": 1, "missing_native": 2})
            self.assertFalse(r.completed(native, start+3*H))
            self.assertTrue(r.completed(native, start+4*H)[0].complete)
            self.assertFalse(r.completed(native, start+8*H)[-1].complete)
            _, coverage = r.native_context(h1, cal, [dict(row, tickVolume=41)], "H4")
            self.assertEqual(coverage["h1_mismatch"], 1)

    def test_splits(self):
        plan = dict(validation_ms=10, test_ms=20)
        with self.assertRaises(ValueError):
            partition(RESERVED[0], RESERVED[0]+1, plan)
        with self.assertRaises(ValueError):
            report([dict(start_ms=1, end_ms=9, exit_close_ms=10)], plan)
        self.assertEqual(partition(1, 9, plan), "development")

    def test_unseen_and_budget(self):
        plan = dict(validation_ms=r.VALIDATION, test_ms=UNSEEN[0][0])
        for start, end in UNSEEN:
            self.assertEqual(partition(start, end-1, plan), "test")
            for a,b in [(start-1, start), (start, end), (end, end+1)]:
                with self.assertRaises(ValueError):
                    partition(a, b, plan)
        self.assertEqual([risk_budget(10000, tf) for tf in ("M5", "M15", "H1")],
                         [10, 20, 40])

    def test_unseen_report_separates_windows_and_requires_exit(self):
        plan = dict(validation_ms=r.VALIDATION, test_ms=UNSEEN[0][0])
        cases = [dict(id=i, start_ms=left, end_ms=left+H, exit_close_ms=left+2*H,
                      reviewed=False, status="resolved", gross_r=2, cost_r=.05,
                      false_break=False, setup="range", symbol="EURUSD", tf="H1", session="London")
                 for i, (left, _) in enumerate(UNSEEN)]
        summaries = report(cases, plan)
        self.assertEqual([s["test_window_ms"] for s in summaries], list(UNSEEN))
        with self.assertRaisesRegex(ValueError, "explicit exit close"):
            report([{key: value for key, value in cases[0].items() if key != "exit_close_ms"}], plan)
        with self.assertRaises(ValueError):
            report([dict(cases[0], exit_close_ms=UNSEEN[0][1])], plan)

    def test_trigger_alignment(self):
        h = bars(120)
        h[-1] = replace(h[-1], open=98, close=102, high=103)
        line = dict(sign=1, first=100, slope=0, width=1, anchor=0)
        self.assertEqual(r.line_break(h, h, [], 119, line)[1], "insufficient_daily_history")
        with patch.object(r, "context", side_effect=["BEARISH", dict(sign=1)]):
            self.assertEqual(r.line_break(h, h, h, 119, line)[1], "daily_conflict")
        with patch.object(r, "context", side_effect=["BULLISH", dict(sign=-1)]):
            self.assertEqual(r.line_break(h, h, h, 119, line)[1], "no_aligned_4h_structure")

    def test_volume_dst(self):
        base = r.utc_ms("2026-10-01T00:00Z")
        h = [replace(b, open_ms=b.open_ms+base, close_ms=b.close_ms+base)
             for b in bars(36*24+14)]
        h[-1] = replace(h[-1], tick_volume=13)
        both = r.matched_volume(h, len(h)-1)
        for result in both.values():
            self.assertEqual(len(result["sample"]), 20)
            self.assertEqual(result["passes"], {"1.3": True, "1.5": False})
            self.assertIn(12, [ms//H%24 for ms in result["sample"]])
        self.assertNotEqual(both["London"]["sample"], both["New York"]["sample"])

    def test_restart_review_exit_rejection(self):
        h = bars(30)
        h[10] = replace(h[10], close=102, high=102)
        h[14] = replace(h[14], close=101)
        for outcome in [dict(status="resolved", exit_index=12), dict(status="no_stop")]:
            s = dict(last=9, zone=dict(low=99, high=101), start=0, freeze_ms=10*H)
            self.assertEqual(r.range_step(s, h, 10)[1], "candidate")
            s = json.loads(json.dumps(s))
            self.assertEqual(r.range_step(s, h, 10)[1], "duplicate")
            self.assertEqual(r.range_step(s, h, 11)[1], "locked")
            r.finish_review(s, outcome)
            for i in range(12, 17):
                reason = r.range_step(s, h, i)[1]
                if i == 12 and "exit_index" in outcome:
                    self.assertEqual(reason, "locked")
                if i == 14 and "exit_index" in outcome:
                    self.assertEqual(s["inside"], 0)
            self.assertNotIn("inside", s)
            self.assertEqual(s["zone"]["high"], 101)

    def test_plan(self):
        h = bars(22)
        h[3] = replace(h[3], low=70)
        h[16] = replace(h[16], low=90)
        fees = r.costs(.03, .01, .01)
        p = r.plan_trade(h, 21, 1, "line", fees)
        self.assertEqual(p["stop"], dict(price=90, swing_ms=16*H, confirmed_ms=19*H))
        self.assertAlmostEqual(p["size_per_balance_price_unit"] * 10 * 1.05, .004)
        self.assertEqual((p["net_rr"], p["target"]), (2, 121.5))
        self.assertEqual(r.plan_trade(h, 21, 1, "line", r.costs())["status"], "unknown_cost")
        self.assertEqual(r.plan_trade(bars(22), 21, 1, "line", fees)["status"], "no_stop")
        h[14] = replace(h[14], high=115)
        self.assertEqual(r.plan_trade(h, 21, 1, "line", fees)["status"], "insufficient_room")
        self.assertEqual(r.resolve_outcome(h, 21, 1, "line", p)["status"], "unresolved")
        h.append(replace(bars(23)[-1], high=122, low=89))
        self.assertEqual(r.resolve_outcome(h, 21, 1, "line", p)["status"], "ambiguous")
        h[-1] = replace(h[-1], low=99)
        self.assertEqual(r.resolve_outcome(h, 21, 1, "line", p)["net_r"], 2.1)

    def test_partial_cost_once(self):
        h = bars(10)
        h[3] = replace(h[3], high=110)
        h[8] = replace(h[8], low=95)
        h[9] = replace(h[9], high=110)
        p = r.plan_trade(h, 7, -1, "range", r.costs(.03, .01, .01, "measured"))
        self.assertEqual(r.resolve_outcome(h, 7, -1, "range", p)["net_r"], -.3)
        h[9] = replace(h[9], high=101, low=90)
        self.assertEqual(r.resolve_outcome(h, 7, -1, "range", p)["net_r"], .7)
