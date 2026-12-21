from dataclasses import replace
from decimal import Decimal
from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from market.live_scanner import process
from market.models import Decision, Proposal
from market.replay import step
from market.setup_quality import evaluate_quality, review_required
from market.test_live_workflow import candidate_inputs
from market.test_replay import make


class SetupQualityTests(TestCase):
    def test_review_threshold_is_strict(self):
        for percent, expected in [(None, False), (Decimal("69.99"), False), (70, False),
                                  (Decimal("70.01"), True), (100, True)]:
            self.assertEqual(review_required(percent), expected)

    def test_continuation_persists_83_points_and_original_evidence(self):
        process(**candidate_inputs())
        first = process(**candidate_inputs(n=1))
        quality = first["setup_quality"]
        self.assertEqual(quality["percent"], 83)
        self.assertEqual(sum(row["deduction"] for row in quality["criteria"]), 17)
        self.assertEqual(sum(row["maximum"] for row in quality["criteria"]), 100)
        self.assertTrue(quality["review_required"])
        self.assertEqual(quality["signal_utc"], first["signal_utc"])
        proposal = Proposal.objects.get()
        self.assertEqual(proposal.confirmation_status, Proposal.Confirmation.PENDING)
        self.assertEqual(proposal.evidence["setup_quality"], quality)
        changed_quote = candidate_inputs(n=1, news={"status": "NEWS BLOCKED"})
        repeated = process(**changed_quote)
        self.assertEqual(repeated["setup_quality"], quality)
        self.assertEqual(Proposal.objects.count(), 1)
        Decision.objects.create(proposal=proposal, action=Decision.Action.WAIT, reason="Review volume.")
        out = StringIO()
        call_command("show_setup_review", str(proposal.id), stdout=out)
        shown = json.loads(out.getvalue())
        self.assertEqual(shown["setup_quality"], quality)
        self.assertEqual(shown["latest_decision"]["action"], "Wait")

    def test_below_threshold_is_recorded_without_opening_review(self):
        for n in (0, 1):
            with patch("market.live_scanner.evaluate_quality", return_value={
                "version": "test", "percent": 70, "review_required": False,
            }):
                result = process(**candidate_inputs(n=n))
        self.assertEqual(result["status"], "recorded without review")
        self.assertEqual(Proposal.objects.get().confirmation_status, Proposal.Confirmation.UNCONFIRMED)

    def test_daily_ambiguity_and_volume_thresholds(self):
        for volume, percent, high_volume in [(129, None, False), (130, 78, False),
                                             (149, 78, False), (150, 85, False), (200, 85, True)]:
            with self.subTest(volume=volume):
                # Different namespaces allow independent freezes at the same fixture cutoff.
                feed = f"fixture/{volume}"
                for n in (0, 1):
                    data = candidate_inputs(n=n, feed=feed)
                    daily = data["candles"]["D1"]
                    data["candles"]["D1"] = [replace(bar, open=201, high=202, low=200, close=201)
                                             for bar in daily]
                    if n:
                        data["candles"]["H1"][-1] = replace(data["candles"]["H1"][-1], tick_volume=volume)
                    result = process(**data)
                if percent is None:
                    self.assertEqual(result["status"], "low volume")
                    self.assertNotIn("setup_quality", result)
                else:
                    quality = result["setup_quality"]
                    self.assertEqual(quality["percent"], percent)
                    self.assertEqual(any(flag["code"] == "REVIEW_NEWS_AND_SPREAD" for flag in quality["flags"]),
                                     high_volume)

    def test_range_weights_and_optional_context(self):
        for tf, expected in (("M15", 100), ("H1", 90), ("H4", 90)):
            for n in (0, 1):
                data = make(tf=tf, n=n)
                if tf != "H4":
                    data["candles"].pop("D1")
                result = step(**data)
            quality = result["setup_quality"]
            self.assertEqual(quality["percent"], expected)
            self.assertEqual(sum(row["maximum"] for row in quality["criteria"]), 100)
            self.assertEqual({row["timeframe"] for row in quality["missing_evidence"]},
                             {"D1"} if tf != "H4" else set())

    def test_holdout_preserves_original_review_policy(self):
        with patch("market.replay.partition", return_value="test"):
            for n in (0, 1):
                data = make(n=n)
                data["spec"].update(phase="test", reviewed=False)
                result = step(**data)
        self.assertNotIn("setup_quality", result)
        self.assertEqual(Proposal.objects.get().confirmation_status, Proposal.Confirmation.PENDING)

    def test_line_reaction_independence_controls_scoring_and_bonus(self):
        snapshot = make(n=1, kind="line")
        rows = snapshot["candles"]
        candles = rows["H1"][-13:-1]
        formation = [{"open_ms": bar.open_ms, "close": 100} for bar in candles]
        zone = dict(first="120", slope="-1", width="1", anchors=[candles[0].open_ms, candles[4].open_ms],
                    confirmed_ms=[candles[2].received_ms, candles[6].received_ms], extra=[candles[8].open_ms])
        frozen = dict(zone=zone, spec=snapshot["spec"], formation=formation)
        context = dict(lower=109, upper=110, structure=dict(sign=1), D1="BULLISH",
                       volume=dict(passes={"1.3": True, "1.5": True}, exceptional=False, rvol=1.5))
        inputs = dict(frozen=frozen, rows=rows, context=context, trigger="H1", sign=1,
                      signal_ms=snapshot["clock"].now_ms)
        self.assertEqual(evaluate_quality(**inputs)["percent"], 100)
        for index in (5, 6, 7):
            formation[index]["close"] = 120 - index
        self.assertEqual(evaluate_quality(**inputs)["percent"], 90)
        for index in (1, 2, 3):
            formation[index]["close"] = 120 - index
        quality = evaluate_quality(**inputs)
        self.assertIsNone(quality["percent"])
        self.assertFalse(quality["review_required"])
