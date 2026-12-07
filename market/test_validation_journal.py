from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import ClockReading, MarketDataValidator, Status, utc_ms
from market.models import Decision, Fill


class ValidationJournalRegressionTests(TestCase):
    def test_blocked_new_entry_keeps_human_decisions_risk_and_exit_journal(self):
        clock = ClockReading(utc_ms('2026-11-30T10:00:00Z'), False, None)
        check = MarketDataValidator({}).validate('EURUSD', 'M15', clock=clock, entry=True)
        self.assertEqual(check.status, Status.CLOCK_SYNC_ERROR)
        call_command('load_demo_data', stdout=StringIO(), verbosity=0)
        call_command('load_demo_data', stdout=StringIO(), verbosity=0)
        self.assertCountEqual(Decision.objects.values_list('action', flat=True), ['WAIT', 'TAKE', 'PASS'])
        approved = Decision.objects.get(action=Decision.Action.TAKE)
        self.assertEqual(approved.proposal.risk['initial_risk_amount'], '20.00')
        self.assertEqual(approved.proposal.stop_loss, Decimal('1.07900'))
        self.assertEqual(approved.proposal.take_profit_1, Decimal('1.08200'))
        self.assertEqual(approved.proposal.take_profit_2, Decimal('1.08300'))
        self.assertEqual(list(approved.fills.values_list('leg', 'quantity')), [
            (Fill.Leg.ENTRY, Decimal(10000)), (Fill.Leg.EXIT, Decimal(5000)), (Fill.Leg.EXIT, Decimal(5000)),
        ])
