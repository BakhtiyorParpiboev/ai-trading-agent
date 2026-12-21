from io import StringIO
import json
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import utc_label
from market.historical_replay import replay_history
from market.models import Proposal, ReplaySetup, SetupNotification
from market.test_replay import END, H


FIXTURES = Path(__file__).resolve().parents[1] / "scripts/test_fixtures/h1"


def fixture(short=False):
    return json.loads((FIXTURES / ("SPX500.json" if short else "BTCUSD.json")).read_text())


class HistoricalTests(TestCase):
    def test_directions_repeatability_and_isolation(self):
        for short in (False, True):
            data = fixture(short)
            result = replay_history(data)
            self.assertEqual([s["at"] for s in result["timeline"]],
                             [utc_label(END + i * H) for i in range(3)])
            candidate, = result["candidates"]
            self.assertEqual(candidate["direction"], "SHORT" if short else "LONG")
            self.assertEqual(candidate["at"], utc_label(END + H))
            self.assertEqual(candidate["frozen_at"], utc_label(END))
            self.assertTrue(all(ms <= END + H for ms in candidate["last_received_ms"].values()))
            for rows in [*data["candles"].values(), data["quotes"]]:
                rows.reverse()
            self.assertEqual(replay_history(data), result)
            for model in (Proposal, ReplaySetup, SetupNotification):
                self.assertFalse(model.objects.exists())

    def test_future_prices_quotes_and_revisions_cannot_change_prefix(self):
        data = fixture()
        baseline = replay_history(data)
        data["candles"]["H1"][-1]["high"] = 9999
        data["quotes"][-1]["ask"] = 9999
        for tf in ("H4", "D1", "H1", "M5"):
            rows = data["candles"][tf]
            closed = [r for r in rows if r["received_ms"] <= END + H][-1]
            rows.append(dict(closed, high=9999, received_ms=END + H + 1))
        data["end_ms"] = END + H
        result = replay_history(data)
        self.assertEqual(result["timeline"], baseline["timeline"][:2])
        self.assertEqual(result["candidates"], baseline["candidates"])

    def test_late_trigger_cannot_generate_backdated_signal(self):
        data = fixture()
        data["candles"]["H1"][-2]["received_ms"] += 1
        result = replay_history(data)
        self.assertEqual(result["timeline"][1]["status"], "DATA_BLOCKED")
        self.assertEqual(result["timeline"][2]["results"][0]["status"], "MISSED_FIRST_BREAK")
        self.assertFalse(result["candidates"])

    def test_quote_receipt_and_incomplete_bar(self):
        data = fixture()
        data["quotes"][1]["received_ms"] += 1
        candidate, = replay_history(data)["candidates"]
        self.assertEqual(candidate["quote_received_ms"], END)
        data["candles"]["H1"][-2]["requested_ms"] -= 1
        self.assertFalse(replay_history(data)["candidates"])

    def test_command_repeats_byte_for_byte(self):
        for name in ("BTCUSD.json", "SPX500.json"):
            outputs = []
            for _ in range(2):
                stream = StringIO()
                call_command("replay_h1", str(FIXTURES / name), stdout=stream)
                outputs.append(stream.getvalue())
            self.assertEqual(outputs[0], outputs[1])
            self.assertEqual(len(json.loads(outputs[0])["candidates"]), 1)
