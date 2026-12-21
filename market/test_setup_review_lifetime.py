import json
from dataclasses import asdict
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import ClockReading, MarketDataValidator, Quote, utc_label
from market.demo_risk import check_risk
from market.live_scanner import process
from market.management.commands.setup_entry_preflight import candidate_preflight
from market.models import Decision, Fill, Proposal
from market.replay import step
from market.setup_notifications import Stage, publish_for_setup, record_review
from market.test_live_workflow import candidate_inputs
from market.test_replay import DAY, make
from market.test_setup_notifications import START, at, scheduled_case, stamp
from scripts.validate_ctrader_feed import Series


class ReviewLifetimeTests(TestCase):
    def test_wait_blocks_entry_and_expires_before_worker_runs(self):
        for tf, minutes in (("M5", 5), ("M15", 15), ("H1", 60)):
            with self.subTest(timeframe=tf):
                proposal = scheduled_case(tf)
                record_review(proposal.pk, Decision.Action.WAIT, "Wait for next close.", now=at(1))
                # A later raw journal approval cannot reopen a parked signal.
                Decision.objects.create(proposal=proposal, action=Decision.Action.TAKE, decided_at=at(2))
                market = Mock()
                before = candidate_preflight(proposal, lambda: ClockReading(stamp(at(minutes)) - 1, True, 0), market)
                after = candidate_preflight(proposal, lambda: ClockReading(stamp(at(minutes)), True, 0), market)
                self.assertEqual(before["status"], "WAIT_FOR_NEXT_CLOSE")
                self.assertEqual(after["status"], "EXPIRED")
                self.assertFalse(after["preflight_passed"])
                market.assert_not_called()
                with patch("market.setup_review.timezone.now", return_value=at(minutes)):
                    out = StringIO()
                    call_command("show_setup_review", str(proposal.pk), stdout=out)
                view = json.loads(out.getvalue())
                self.assertEqual(view["confirmation_status"], "EXPIRED")
                self.assertEqual(proposal.setup_notifications.get(stage=Stage.FINAL).status, "PENDING")
                self.assertEqual([row["stage"] for row in publish_for_setup(proposal.pk, now=at(minutes))], [Stage.FINAL])
                self.assertEqual(publish_for_setup(proposal.pk, now=at(minutes + 1)), [])

    def test_preflight_discards_a_quote_response_crossing_the_boundary(self):
        proposal = scheduled_case()
        Decision.objects.create(proposal=proposal, action=Decision.Action.TAKE, decided_at=START)
        clock = Mock(side_effect=[ClockReading(stamp(at(5)) - 1, True, 0), ClockReading(stamp(at(5)), True, 0)])
        market = Mock(return_value=dict(status="VALID", preflight_passed=True))
        result = candidate_preflight(proposal, clock, market)
        self.assertEqual(result["status"], "EXPIRED")
        self.assertFalse(result["preflight_passed"])
        market.assert_called_once()

    def test_confirmed_candidate_passes_only_its_own_market_checks(self):
        process(**candidate_inputs())
        data = candidate_inputs(n=1)
        process(**data)
        proposal = Proposal.objects.get()
        Decision.objects.create(proposal=proposal, action=Decision.Action.TAKE, decided_at=proposal.proposed_at)
        module = "market.management.commands.setup_entry_preflight"
        now_ms = data["clock"].now_ms + 10_000
        with (
            TemporaryDirectory() as folder,
            patch(f"{module}.CTraderFeed") as feed,
            patch(f"{module}.read_config") as read,
            patch(f"{module}.SystemClock", return_value=lambda: ClockReading(now_ms, True, 0)),
        ):
            read.return_value = MarketDataValidator({"EURUSD": data["calendar"]})
            path = Path(folder, "quotes.json")
            path.write_text(json.dumps(dict(symbol="EURUSD", environment="demo", session="London", quotes=[
                asdict(Quote(now_ms - i * DAY, 100, 101)) for i in range(1, 21)
            ])))
            root = Path(__file__).resolve().parents[1]
            inputs = json.loads((root / "scripts/test_fixtures/demo-risk.json").read_text())
            inputs["account"]["source_ms"] = now_ms
            inputs["contract"].update(price_step="1", units_per_lot="1")
            snapshot = Path(folder, "account.json")
            snapshot.write_text(json.dumps(inputs))
            proposal.stop_loss = 101
            proposal.save(update_fields=["stop_loss"])
            for age_ms, passed in ((3001, False), (3000, True)):
                with self.subTest(quote_age_ms=age_ms):
                    feed.return_value.read.return_value = {
                        Series("EURUSD", "H1"): dict(quote=asdict(Quote(now_ms - age_ms, 110, 111)))
                    }
                    out = StringIO()
                    call_command("setup_entry_preflight", str(proposal.pk), "--calendar", "unused",
                                 "--spread-history", str(path), "--risk-inputs", str(snapshot),
                                 "--risk-limits", str(root / "config/demo/risk-limits.example.json"), stdout=out)
                    result = json.loads(out.getvalue())
                    self.assertEqual(result["preflight_passed"], passed)
                    self.assertEqual(result["market_checks"]["status"], "VALID" if passed else "STALE_QUOTE")
                    self.assertEqual(result["risk_checks"]["status"], "PASS" if passed else "BLOCK")
                    self.assertEqual(result["status"], "VALID" if passed else "RISK_BLOCKED")
                    self.assertEqual(result["risk_checks"]["entry"], "111")
                    self.assertEqual(result["market_checks"]["spread"]["status"],
                                     "NORMAL" if passed else "BLOCK_QUOTE")
                    self.assertEqual(result["market_checks"]["expected_candle_open"],
                                     utc_label(proposal.evidence["trigger"]["open_ms"]))

            audit_files = set()
            for currency, stop, minimum, blocked_by in (
                ("USD", 101, "3", "size"),
                ("USD", 110, "0.01", "stop"),
                ("EUR", 101, "0.01", "conversion"),
            ):
                with self.subTest(blocked_by=blocked_by), self.settings(BASE_DIR=Path(folder)):
                    inputs["account"]["currency"] = currency
                    inputs["contract"]["min_lot"] = minimum
                    snapshot.write_text(json.dumps(inputs))
                    proposal.stop_loss = stop
                    proposal.save(update_fields=["stop_loss"])
                    out = StringIO()
                    call_command("setup_entry_preflight", str(proposal.pk), "--calendar", "unused",
                                 "--spread-history", str(path), "--risk-inputs", str(snapshot),
                                 "--risk-limits", str(root / "config/demo/risk-limits.example.json"), stdout=out)
                    result = json.loads(out.getvalue())
                    self.assertTrue(result["market_checks"]["preflight_passed"])
                    self.assertFalse(result["preflight_passed"])
                    self.assertFalse(result["entry_authorized"])
                    self.assertEqual(result["status"], "RISK_BLOCKED")
                    self.assertEqual(result["risk_checks"]["blocked_by"], [blocked_by])
                    self.assertEqual(result["risk_checks"]["lots"], "0")
                    files = set(Path(folder, "output/demo-risk-audit").glob("*.json"))
                    audit, = files - audit_files
                    audit_files = files
                    record = json.loads(audit.read_text())
                    self.assertEqual(record["proposal_id"], str(proposal.pk))
                    self.assertEqual(record["result"], result["risk_checks"])
                    saved = record["evaluated_inputs"]
                    self.assertEqual(saved["snapshot"]["quote"]["ask"], 111)
                    self.assertEqual(check_risk(**saved), record["result"])

            for missing in ("inputs", "stop"):
                if missing == "stop":
                    proposal.stop_loss = None
                    proposal.save(update_fields=["stop_loss"])
                flags = [] if missing == "inputs" else [
                    "--risk-inputs", str(snapshot), "--risk-limits", str(root / "config/demo/risk-limits.example.json")]
                out = StringIO()
                call_command("setup_entry_preflight", str(proposal.pk), "--calendar", "unused",
                             "--spread-history", str(path), *flags, stdout=out)
                result = json.loads(out.getvalue())
                self.assertTrue(result["market_checks"]["preflight_passed"])
                self.assertFalse(result["preflight_passed"])
                self.assertEqual(result["risk_checks"]["lots"], "0")
                self.assertEqual(result["status"], "RISK_BLOCKED")

    def test_late_next_candle_still_expires_the_old_live_review(self):
        process(**candidate_inputs())
        process(**candidate_inputs(n=1))
        proposal = Proposal.objects.get()
        record_review(proposal.pk, Decision.Action.WAIT, "Check the next candle.", now=proposal.proposed_at)
        delayed = candidate_inputs(n=2)
        delayed["candles"]["H1"].pop()
        self.assertEqual(process(**delayed)["status"], "DATA_BLOCKED")
        cutoff = proposal.setup_notifications.get(stage=Stage.FINAL).due_at
        result = candidate_preflight(proposal, lambda: delayed["clock"], Mock())
        self.assertEqual(result["status"], "EXPIRED")
        self.assertEqual([row["stage"] for row in publish_for_setup(proposal.pk, now=cutoff)], [Stage.FINAL])

    def test_h4_range_uses_h1_trigger_deadline(self):
        step(**make(tf="H4"))
        step(**make(tf="H4", n=1))
        proposal = Proposal.objects.get()
        self.assertEqual(proposal.trigger_timeframe, "1H")
        self.assertEqual(stamp(proposal.proposed_at) + 3_600_000,
                         stamp(datetime.fromisoformat(proposal.evidence["review_deadline_utc"])))

    def test_position_monitoring_continues_after_the_signal_window(self):
        step(**make())
        step(**make(n=1))
        proposal = Proposal.objects.get()
        decision = Decision.objects.create(proposal=proposal, action=Decision.Action.TAKE,
                                           decided_at=proposal.proposed_at)
        Fill.objects.create(decision=decision, leg=Fill.Leg.ENTRY, price=100, quantity=1,
                            filled_at=proposal.proposed_at)
        result = step(**make(n=2))
        self.assertEqual(result["context"]["previous_review"]["state"], "EXPIRED")
        self.assertEqual(result["status"], "MONITORING")
