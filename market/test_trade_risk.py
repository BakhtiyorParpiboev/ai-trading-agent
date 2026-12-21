import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from market.models import Proposal
from market.live_scanner import process
from market.test_live_workflow import candidate_inputs
from market.trade_risk import risk_basis, trade_plan


def eurusd_inputs():
    return dict(
        basis=dict(timeframe="H1", atr_exact="3/2500", structural_swing={"price": "1.09850"}),
        direction="LONG", setup="continuation", entry="1.10000",
        balance="10000", account_currency="USD", price_step="0.00001",
        value_per_price_unit_per_lot="100000", cost_per_lot="8",
        min_lot="0.01", lot_step="0.01", max_lot="100", atr_buffer="0.25",
        first_obstacle="1.11000",
    )


class TradeRiskTests(TestCase):
    def test_structural_atr_stop_two_net_r_and_budget_with_costs(self):
        inputs = eurusd_inputs()
        for timeframe, budget, maximum in [("M5", "10", "0.05"), ("M15", "20", "0.1"), ("H1", "40", "0.21")]:
            with self.subTest(timeframe=timeframe):
                inputs["basis"]["timeframe"] = timeframe
                plan = trade_plan(**inputs)
                self.assertEqual(plan["sl"], "1.0982")
                self.assertEqual(plan["tp1"], "1.10384")
                self.assertEqual(plan["net_reward_risk"], "2")
                self.assertEqual(plan["risk_cash_limit"], budget)
                self.assertEqual(plan["lots"], maximum)
                self.assertFalse(plan["entry_authorized"])
        self.assertEqual(plan["risk_cash_used"], "39.48")

    def test_manual_prices_trigger_recalculation_and_clearance_flag(self):
        plan = trade_plan(**dict(eurusd_inputs(), manual_sl="1.09800", manual_tp1="1.10400",
                                first_obstacle="1.10350"))
        self.assertEqual(plan["lots"], "0.19")
        self.assertEqual(plan["risk_cash_used"], "39.52")
        self.assertEqual(plan["flags"], ["NET_RRR_BELOW_2", "INSUFFICIENT_TARGET_ROOM"])
        self.assertEqual(plan["stop_source"], "manual")
        too_small = trade_plan(**dict(eurusd_inputs(), min_lot="0.3"))
        self.assertEqual(too_small["lots"], "0")
        self.assertIn("MINIMUM_LOT_EXCEEDS_BUDGET_OR_LIMIT", too_small["flags"])

    def test_sideways_short_has_two_equal_permitted_legs_and_tick_rounded_targets(self):
        plan = trade_plan(
            basis=dict(timeframe="M15", atr_exact="1", structural_swing={"price": "101"}),
            direction="SHORT", setup="sideways", entry="100", balance="10000", account_currency="USD",
            price_step="0.25", value_per_price_unit_per_lot="100", cost_per_lot="5",
            min_lot="0.01", lot_step="0.01", max_lot="5", atr_buffer="0.25", first_obstacle="98",
        )
        self.assertEqual((plan["sl"], plan["tp1"], plan["tp2"]), ("101.25", "99.25", "98.75"))
        self.assertEqual((plan["lots"], plan["lots_per_exit"]), ("0.14", "0.07"))
        self.assertEqual(plan["risk_cash_used"], "18.2")

    def test_candidate_atr_is_closed_and_review_overrides_do_not_approve(self):
        process(**candidate_inputs())
        result = process(**candidate_inputs(n=1))
        candidate = Proposal.objects.get()
        atr = result["risk_basis"]
        self.assertEqual(atr["signal_utc"], result["signal_utc"])
        self.assertEqual(atr["timeframe"], "H1")
        bad = candidate_inputs(n=1)
        with self.assertRaisesRegex(ValueError, "through the signal close"):
            risk_basis(bad["candles"]["H1"], timeframe="H1", direction="LONG",
                       signal_ms=bad["clock"].now_ms, closes=[])
        broker = eurusd_inputs()
        with TemporaryDirectory() as folder:
            path = Path(folder, "broker.json")
            path.write_text(json.dumps({key: broker[key] for key in (
                "balance", "account_currency", "price_step", "value_per_price_unit_per_lot",
                "cost_per_lot", "min_lot", "lot_step", "max_lot",
            )}))
            out = StringIO()
            with patch("market.setup_review.timezone.now", return_value=candidate.proposed_at):
                call_command("review_trade_risk", str(candidate.pk), "--broker-inputs", str(path),
                             "--sl", "101", "--tp1", "137.01", "--save-draft", stdout=out)
        plan = json.loads(out.getvalue())
        self.assertTrue(plan["draft_saved"])
        self.assertFalse(plan["entry_authorized"])
        candidate.refresh_from_db()
        self.assertEqual(candidate.risk["review_draft"]["sl"], "101")
        self.assertIsNone(candidate.stop_loss)
        self.assertEqual(candidate.confirmation_status, Proposal.Confirmation.PENDING)
