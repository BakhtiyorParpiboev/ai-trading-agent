from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from market.models import Proposal, ReplaySetup
from market.replay import step
from market.live_scanner import process
from market.setup_notifications import Status, publish_for_setup
from market.test_live_workflow import candidate_inputs
from market.test_setup_notifications import START, scheduled_case
from market.test_replay import make


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
class ConcurrentReplayTests(TransactionTestCase):
    def test_duplicate_freeze_and_scan(self):
        barrier = Barrier(2)

        def replay_once(n):
            try:
                args = make(n=n)
                barrier.wait(timeout=10)
                return step(**args)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            freezes = list(workers.map(replay_once, [0, 0]))
            self.assertEqual({f["status"] for f in freezes}, {"frozen", "existing"})
            a, b = workers.map(replay_once, [1, 1])
        self.assertEqual(a, b)
        self.assertEqual(ReplaySetup.objects.count(), 1)
        self.assertEqual(Proposal.objects.count(), 1)
        self.assertEqual(Proposal.objects.get().risk, dict(balance_risk_bps=40, target_r=1))

    def test_live_cross_setup_candidates_use_one_database_identity(self):
        sessions = ("London", "New York")
        for session in sessions:
            process(**candidate_inputs(session=session))
        barrier = Barrier(2)

        def scan(session):
            try:
                args = candidate_inputs(n=1, session=session)
                barrier.wait(timeout=10)
                return process(**args)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            a, b = workers.map(scan, sessions)
        self.assertEqual({a["status"], b["status"]}, {"pending review", "existing candidate"})
        self.assertEqual(a["candidate_id"], b["candidate_id"])
        proposal = Proposal.objects.get()
        self.assertEqual(a["setup_quality"], b["setup_quality"])
        self.assertEqual(a["setup_quality"], proposal.evidence["setup_quality"])
        self.assertEqual(a["setup_quality"]["percent"], 83)

    def test_parallel_dispatchers_publish_one_inbox_notification(self):
        proposal = scheduled_case()
        barrier = Barrier(2)

        def dispatch():
            try:
                barrier.wait(timeout=10)
                return publish_for_setup(proposal.pk, now=START)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = [future.result() for future in (workers.submit(dispatch), workers.submit(dispatch))]
        self.assertEqual(len(first) + len(second), 1)
        self.assertEqual(proposal.setup_notifications.filter(status=Status.PUBLISHED).count(), 1)
