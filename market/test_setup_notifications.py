from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import Calendar, Session, utc_ms
from market.live_scanner import process
from market.models import Decision, Proposal
from market.replay import step
from market.setup_notifications import Stage, Status, publish_for_setup, record_review, schedule
from market.setup_review import next_close
from market.test_live_workflow import candidate_inputs
from market.test_replay import make

START = datetime(2026, 8, 31, 10, 0, tzinfo=timezone.utc)


def at(minutes):
    return START + timedelta(minutes=minutes)


def stamp(value):
    return utc_ms(value.isoformat())


def calendar():
    return Calendar(stamp(at(-60)), stamp(at(150)), (Session(stamp(at(-60)), stamp(at(150)), "test"),),
                    dict(M5=0, M15=0, H1=0))


def scheduled_case(timeframe="M5"):
    proposal = Proposal.objects.create(
        instrument="EUR/USD", direction=Proposal.Direction.LONG, proposed_at=START,
        confirmation_status=Proposal.Confirmation.PENDING, rule_version="fixture",
        trigger_timeframe={"M5": "5M", "M15": "15M", "H1": "1H"}[timeframe],
        evidence={"setup_quality": {"percent": 83}},
    )
    schedule(proposal, calendar(), timeframe)
    return proposal


class SetupNotificationTests(TestCase):
    def test_halfway_schedules_for_m5_m15_and_h1(self):
        for tf, duration in [("M5", 5), ("M15", 15), ("H1", 60)]:
            with self.subTest(timeframe=tf):
                proposal = scheduled_case(tf)
                schedule(proposal, calendar(), tf)
                self.assertEqual(list(proposal.setup_notifications.values_list("stage", "due_at")), [
                    (Stage.INITIAL, START), (Stage.REMINDER, at(duration / 2)), (Stage.FINAL, at(duration)),
                ])
        split = Calendar(stamp(at(-10)), stamp(at(10)), (
            Session(stamp(at(-10)), stamp(at(2)), "first"),
            Session(stamp(at(3)), stamp(at(10)), "second"),
        ), dict(M5=0))
        self.assertEqual(next_close(split, "M5", stamp(START)), stamp(at(5)))

    def test_initial_reminder_and_final_are_published_once(self):
        proposal = scheduled_case()
        first = publish_for_setup(proposal.pk, now=START)[0]
        self.assertEqual(first["stage"], Stage.INITIAL)
        self.assertEqual(first["setup_percent"], 83)
        self.assertEqual(publish_for_setup(proposal.pk, now=at(2.49)), [])
        middle = publish_for_setup(proposal.pk, now=at(2.5))[0]
        self.assertNotEqual(middle["notification_id"], first["notification_id"])
        self.assertEqual(middle["stage"], Stage.REMINDER)
        self.assertEqual(publish_for_setup(proposal.pk, now=at(4.99)), [])
        last = publish_for_setup(proposal.pk, now=at(5))[0]
        self.assertEqual(last["stage"], Stage.FINAL)
        self.assertEqual(publish_for_setup(proposal.pk, now=at(6)), [])
        proposal.refresh_from_db()
        self.assertEqual(proposal.confirmation_status, Proposal.Confirmation.EXPIRED)

    def test_reject_disqualifies_and_wait_keeps_only_final(self):
        rejected = scheduled_case()
        publish_for_setup(rejected.pk, now=START)
        record_review(rejected.pk, Decision.Action.PASS, "No target room.", now=at(1))
        self.assertEqual(publish_for_setup(rejected.pk, now=at(5)), [])
        rejected.refresh_from_db()
        self.assertEqual(rejected.confirmation_status, Proposal.Confirmation.FAILED)
        self.assertEqual(rejected.setup_notifications.filter(status=Status.CANCELLED).count(), 2)

        waiting = scheduled_case()
        publish_for_setup(waiting.pk, now=START)
        record_review(waiting.pk, Decision.Action.WAIT, "Review the next candle.", now=at(1))
        self.assertEqual(publish_for_setup(waiting.pk, now=at(2.5)), [])
        self.assertEqual([row["stage"] for row in publish_for_setup(waiting.pk, now=at(5))], [Stage.FINAL])
        with self.assertRaisesRegex(ValueError, "no longer open"):
            record_review(waiting.pk, Decision.Action.WAIT, "Late.", now=at(5))

    def test_recent_confirmation_cancels_alerts_and_late_resume_only_publishes_final(self):
        approved = scheduled_case()
        publish_for_setup(approved.pk, now=START)
        Decision.objects.create(proposal=approved, action=Decision.Action.TAKE, reason="Manual confirmation.",
                                decided_at=at(1))
        self.assertEqual(publish_for_setup(approved.pk, now=at(5)), [])
        overdue = scheduled_case()
        self.assertEqual([row["stage"] for row in publish_for_setup(overdue.pk, now=at(6))], [Stage.FINAL])

    def test_live_watcher_schedules_and_review_commands_print_published_inbox(self):
        process(**candidate_inputs())
        result = process(**candidate_inputs(n=1))
        proposal = Proposal.objects.get()
        self.assertEqual(result["notification_schedule"]["status"], "SCHEDULED")
        self.assertEqual(proposal.setup_notifications.count(), 3)
        with patch("market.setup_notifications.timezone.now", return_value=proposal.proposed_at):
            output = StringIO()
            call_command("publish_setup_notifications", stdout=output)
            self.assertEqual(json.loads(output.getvalue())["stage"], Stage.INITIAL)
            output = StringIO()
            call_command("record_setup_review", str(proposal.id), "wait", "--reason", "Review the next H1 close.",
                         stdout=output)
            self.assertEqual(json.loads(output.getvalue())["review_state"], "WAIT_FOR_NEXT_CLOSE")
        output = StringIO()
        call_command("show_setup_review", str(proposal.id), stdout=output)
        self.assertEqual([item["status"] for item in json.loads(output.getvalue())["setup_notifications"]],
                         [Status.PUBLISHED, Status.CANCELLED, Status.PENDING])

    def test_replay_and_candidates_below_gate_are_not_scheduled(self):
        step(**make())
        step(**make(n=1))
        with patch("market.live_scanner.evaluate_quality", return_value={"percent": 70, "review_required": False}):
            process(**candidate_inputs())
            process(**candidate_inputs(n=1))
        self.assertEqual(Proposal.objects.count(), 2)
        for proposal in Proposal.objects.all():
            self.assertFalse(proposal.setup_notifications.exists())
