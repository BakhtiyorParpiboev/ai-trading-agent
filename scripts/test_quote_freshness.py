"""FQ-01 freshness checks: a stale quote is flagged and a fresh quote passes.

Verification uses both real captured OANDA demo rows (docs/validation/2026-11-25)
and synthetic edge cases. The captured rows carry a genuine MT5 source
timestamp (tick_time_msc) and the estimated UTC read time, so age is measured
from the source event per the FQ-01 contract rule. Thresholds are supplied by
each test; the module hard-codes no production freshness limit.
"""

import csv
import unittest
from pathlib import Path

from scripts.quote_freshness import (
    FreshnessPolicy,
    evaluate_quote_freshness,
    MAX_PLAUSIBLE_TICK_MSC,
)


# The pilot conversion documented for the OANDA demo captures: the source tick
# clock ran UTC+02:00, so subtract two hours to reach UTC before measuring age.
DEMO_SOURCE_OFFSET_S = -7200

CAPTURE = (
    Path(__file__).resolve().parents[1]
    / 'docs' / 'validation' / '2026-11-25'
    / 'mt5-quote-capture-USDCHF-1795608237.csv'
)


def load_capture_rows():
    with CAPTURE.open(encoding='ascii', newline='') as handle:
        return [row for row in csv.DictReader(handle) if row['status'] == 'ok']


class CapturedDemoQuoteTests(unittest.TestCase):
    """Drive the evaluator with real captured demo rows."""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_capture_rows()
        assert cls.rows, 'expected captured demo rows'

    def test_captured_fresh_quote_passes(self):
        # First captured row, evaluated at its own read time with a generous
        # limit. The source is ~1.26 s old after the UTC+02:00 conversion.
        row = self.rows[0]
        evaluated_s = int(row['observed_utc_msc_estimate']) / 1000
        policy = FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=2,
                                 source_offset_seconds=DEMO_SOURCE_OFFSET_S)
        result = evaluate_quote_freshness(
            tick_time_msc=int(row['tick_time_msc']),
            evaluated_utc_s=evaluated_s, policy=policy,
            symbol=row['symbol'], mode='captured')

        self.assertTrue(result['fresh'])
        self.assertTrue(result['authorizes_scan'])
        self.assertEqual(result['check'], 'fresh')
        self.assertGreater(result['age_seconds'], 0)
        self.assertLessEqual(result['age_seconds'], policy.max_age_seconds)

    def test_captured_quote_goes_stale_when_evaluated_later(self):
        # The same real quote is stale once the evaluation time advances past
        # the limit. An old quote must not authorize a scan.
        row = self.rows[0]
        read_s = int(row['observed_utc_msc_estimate']) / 1000
        policy = FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=2,
                                 source_offset_seconds=DEMO_SOURCE_OFFSET_S)
        result = evaluate_quote_freshness(
            tick_time_msc=int(row['tick_time_msc']),
            evaluated_utc_s=read_s + 60, policy=policy,
            symbol=row['symbol'], mode='captured')

        self.assertFalse(result['fresh'])
        self.assertFalse(result['authorizes_scan'])
        self.assertEqual(result['check'], 'stale')
        self.assertGreater(result['age_seconds'], policy.max_age_seconds)

    def test_captured_last_quote_also_classifies(self):
        # Sanity on the last real row: fresh at read time, stale long after.
        row = self.rows[-1]
        read_s = int(row['observed_utc_msc_estimate']) / 1000
        policy = FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=2,
                                 source_offset_seconds=DEMO_SOURCE_OFFSET_S)
        fresh = evaluate_quote_freshness(
            tick_time_msc=int(row['tick_time_msc']), evaluated_utc_s=read_s,
            policy=policy, symbol=row['symbol'], mode='captured')
        stale = evaluate_quote_freshness(
            tick_time_msc=int(row['tick_time_msc']), evaluated_utc_s=read_s + 3600,
            policy=policy, symbol=row['symbol'], mode='captured')
        self.assertTrue(fresh['fresh'])
        self.assertEqual(stale['check'], 'stale')


class SyntheticEdgeCaseTests(unittest.TestCase):
    """Edge cases the captured sample does not cover."""

    def policy(self, **kwargs):
        base = dict(max_age_seconds=5, future_tolerance_seconds=2)
        base.update(kwargs)
        return FreshnessPolicy(**base)

    def evaluate(self, tick_time_msc, evaluated_utc_s, **policy_kwargs):
        return evaluate_quote_freshness(
            tick_time_msc=tick_time_msc, evaluated_utc_s=evaluated_utc_s,
            policy=self.policy(**policy_kwargs), symbol='EURUSD', mode='synthetic')

    def test_fresh_within_limit_passes(self):
        now_ms = 1_700_000_000_000
        result = self.evaluate(now_ms - 1000, now_ms / 1000)
        self.assertTrue(result['fresh'])
        self.assertEqual(result['check'], 'fresh')

    def test_exactly_at_limit_is_fresh(self):
        now_ms = 1_700_000_000_000
        result = self.evaluate(now_ms - 5000, now_ms / 1000)  # exactly 5 s old
        self.assertTrue(result['fresh'])

    def test_just_past_limit_is_stale(self):
        now_ms = 1_700_000_000_000
        result = self.evaluate(now_ms - 5001, now_ms / 1000)
        self.assertFalse(result['fresh'])
        self.assertEqual(result['check'], 'stale')

    def test_missing_timestamp_is_flagged(self):
        result = self.evaluate(None, 1_700_000_000)
        self.assertFalse(result['fresh'])
        self.assertEqual(result['check'], 'missing_source_timestamp')

    def test_zero_timestamp_is_invalid(self):
        result = self.evaluate(0, 1_700_000_000)
        self.assertFalse(result['fresh'])
        self.assertEqual(result['check'], 'invalid_source_timestamp')

    def test_negative_timestamp_is_invalid(self):
        result = self.evaluate(-1, 1_700_000_000)
        self.assertEqual(result['check'], 'invalid_source_timestamp')

    def test_out_of_range_timestamp_is_invalid(self):
        result = self.evaluate(MAX_PLAUSIBLE_TICK_MSC + 1, 5_000_000_000)
        self.assertEqual(result['check'], 'invalid_source_timestamp')

    def test_non_integer_timestamp_is_invalid(self):
        result = self.evaluate('not-a-number', 1_700_000_000)
        self.assertEqual(result['check'], 'invalid_source_timestamp')

    def test_boolean_timestamp_is_missing(self):
        # bool is an int subclass; reject it as a missing/garbage timestamp.
        result = self.evaluate(True, 1_700_000_000)
        self.assertEqual(result['check'], 'missing_source_timestamp')

    def test_future_within_tolerance_passes(self):
        now_ms = 1_700_000_000_000
        result = self.evaluate(now_ms + 1000, now_ms / 1000)  # 1 s ahead, tol 2 s
        self.assertTrue(result['fresh'])

    def test_future_beyond_tolerance_is_flagged(self):
        now_ms = 1_700_000_000_000
        result = self.evaluate(now_ms + 3000, now_ms / 1000)  # 3 s ahead, tol 2 s
        self.assertFalse(result['fresh'])
        self.assertEqual(result['check'], 'future_source_timestamp')

    def test_no_flagged_result_authorizes_a_scan(self):
        now_ms = 1_700_000_000_000
        for tick in (None, 0, -1, now_ms - 10_000, now_ms + 60_000):
            with self.subTest(tick=tick):
                result = self.evaluate(tick, now_ms / 1000)
                if not result['fresh']:
                    self.assertFalse(result['authorizes_scan'])


class PolicyValidationTests(unittest.TestCase):
    def test_rejects_negative_max_age(self):
        with self.assertRaises(ValueError):
            FreshnessPolicy(max_age_seconds=-1, future_tolerance_seconds=2)

    def test_rejects_negative_tolerance(self):
        with self.assertRaises(ValueError):
            FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=-1)

    def test_rejects_non_integer_offset(self):
        with self.assertRaises(ValueError):
            FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=2,
                            source_offset_seconds=1.5)

    def test_frozen(self):
        policy = FreshnessPolicy(max_age_seconds=5, future_tolerance_seconds=2)
        with self.assertRaises(Exception):
            policy.max_age_seconds = 10


if __name__ == '__main__':
    unittest.main()
