from django.test import TestCase

from market.auto_m15 import discover
from market.data_validation import DEFAULTS
from market.instruments import INSTRUMENTS
from market.models import Proposal, ReplaySetup
from market.test_replay import make


def frame(symbol="BTCUSD", n=0, short=False):
    data = make(n=n, tf="M15", short=short)
    return dict(symbol=symbol, session="London", feed="cTrader/demo/spotware-demo",
                clock=data["clock"], calendar=data["calendar"], candles=data["candles"],
                quote=data["quote"], connected=True, news={"status": "NEWS UNKNOWN"},
                context_limits={tf: DEFAULTS["H1"] for tf in ("H4", "D1")})


class M15Tests(TestCase):
    def test_four_symbols_and_repeat(self):
        for i, (symbol, label) in enumerate(INSTRUMENTS.items()):
            short = bool(i % 2)
            self.assertEqual(discover(**frame(symbol, 0, short))["status"], "frozen")
            trigger = frame(symbol, 1, short)
            result = discover(**trigger)
            self.assertFalse(result["entry_authorized"])
            proposal = Proposal.objects.get(pk=result["candidate_id"])
            self.assertEqual(proposal.instrument, label)
            self.assertEqual(proposal.direction, "SHORT" if short else "LONG")
            self.assertEqual(proposal.trigger_timeframe, "15M")
            self.assertEqual(proposal.evidence["mode"], "demo")
            self.assertEqual(proposal.setup_notifications.count(), 3)
            self.assertEqual(discover(**trigger)["status"], "WAIT_NEXT_CLOSE")
        self.assertEqual(Proposal.objects.count(), 4)

    def test_no_backdated_breakout(self):
        discover(**frame())
        self.assertEqual(discover(**frame(n=2))["status"], "MISSED_CLOSE")
        self.assertFalse(Proposal.objects.exists())

    def test_missing_trigger_data(self):
        data = frame()
        data["candles"]["M15"].pop()
        self.assertEqual(discover(**data)["status"], "DATA_BLOCKED")
        self.assertFalse(ReplaySetup.objects.exists())

    def test_blocked_h1_does_not_stop_m15_or_telegram(self):
        from io import StringIO
        from unittest.mock import patch
        from datetime import datetime, timezone
        from market.management.commands.auto_h1 import Command, scan_both
        self.assertEqual(scan_both(**frame())["scans"]["M15"]["status"], "frozen")
        data = frame(n=1)
        scans = scan_both(**data)["scans"]
        self.assertEqual(scans["H1"]["status"], "DATA_BLOCKED")
        self.assertIn("candidate_id", scans["M15"])
        now = datetime.fromtimestamp(data["clock"].now_ms / 1000, timezone.utc)
        with patch("django.utils.timezone.now", return_value=now), patch(
            "market.management.commands.auto_h1.deliver_notification", return_value={"message_id": 1}
        ) as send:
            command = Command(stdout=StringIO())
            command.publish_reviews(True)
            command.publish_reviews(True)
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0]["trigger_timeframe"], "15M")
