from django.test import TestCase
from market.auto_h1 import discover
from market.models import Proposal, ReplaySetup
from market.test_live_workflow import candidate_inputs
from market.test_replay import make


def inputs(n=0, short=False):
    data = candidate_inputs(n=n, symbol="SPX500" if short else "BTCUSD", connected=True)
    for key in ("action", "direction", "origin_ms"):
        del data[key]
    if short:
        data["candles"] = make(n=n, kind="line", short=True)["candles"]
    return data


class AutoTests(TestCase):
    def test_repeat_and_restart(self):
        for short in (False, True):
            data = inputs(short=short)
            self.assertEqual(discover(**data)["results"][0]["status"], "frozen")
            discover(**data)
            self.assertFalse(Proposal.objects.filter(instrument="SPX500" if short else "BTC/USD").exists())
            trigger = inputs(1, short)
            discover(**trigger)
            discover(**trigger)
        self.assertEqual(set(Proposal.objects.values_list("direction", flat=True)), {"LONG", "SHORT"})
        self.assertEqual(Proposal.objects.count(), 2)

    def test_missing_history_blocks_discovery(self):
        d = inputs()
        d["candles"]["H1"].pop(10)
        self.assertEqual(discover(**d)["status"], "DATA_BLOCKED")
        self.assertFalse(ReplaySetup.objects.exists())

    def test_search_continues_after_consumed_line(self):
        from dataclasses import replace
        from market.data_validation import DURATION_MS
        discover(**inputs())
        discover(**inputs(1))
        new = inputs()
        delta = 48 * DURATION_MS["H1"]
        new["clock"] = replace(new["clock"], now_ms=new["clock"].now_ms + delta)
        new["quote"] = replace(new["quote"], source_ms=new["quote"].source_ms + delta)
        cal = new["calendar"]
        new["calendar"] = replace(cal, verified_until_ms=cal.verified_until_ms + delta,
                                  sessions=(replace(cal.sessions[0], close_ms=cal.sessions[0].close_ms + delta),))
        for tf, bars in new["candles"].items():
            new["candles"][tf] = [
                replace(c, open_ms=c.open_ms + delta, requested_ms=c.requested_ms + delta,
                        received_ms=c.received_ms + delta) for c in bars]
        self.assertEqual(discover(**new)["results"][0]["status"], "frozen")
        self.assertEqual(ReplaySetup.objects.filter(state="ARMED").count(), 1)

    def test_telegram_only_for_new_demo_notices(self):
        from unittest.mock import patch
        from io import StringIO
        from market.management.commands.auto_h1 import Command
        from market.test_setup_notifications import scheduled_case, START
        from datetime import timedelta

        def setup(symbol):
            proposal = scheduled_case("H1")
            proposal.evidence["source"] = dict(feed="cTrader/demo/spotware-demo", symbol=symbol)
            proposal.instrument = symbol
            proposal.save()
            return proposal

        setup("SPX500")
        other = setup("GBPUSD")
        cmd = Command(stdout=StringIO())
        with patch("market.management.commands.auto_h1.deliver_notification", return_value={"message_id": 1}) as send:
            for minute in (0, 5, 30, 35, 60, 65):
                with patch("django.utils.timezone.now", return_value=START + timedelta(minutes=minute)):
                    cmd.publish_reviews(True)
            self.assertEqual([c.args[0]["stage"] for c in send.call_args_list],
                             ["INITIAL", "REMINDER", "FINAL"])
            self.assertTrue(all(c.args[0]["instrument"] == "SPX500" for c in send.call_args_list))
            self.assertEqual(other.setup_notifications.filter(status="PENDING").count(), 3)
