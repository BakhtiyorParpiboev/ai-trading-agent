from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase

from market.bias_timeframes import TimeframeBiasV1
from market.tests import candles
from market.trendline_anchor import AnchorConfig, TrendlineAnchorV1, atr_series

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def fixture(lows=None):
    lows = lows or [105, 104, 100, 104, 105, 105, 102, 106, 107, 103.5, 108, 109]
    return [SimpleNamespace(opened_at=START + timedelta(hours=i), open=110., high=112.,
                            low=float(low), close=110., instrument='EUR/USD', timeframe='1H')
            for i, low in enumerate(lows)]


class AnchorTests(TestCase):
    def setUp(self):
        self.config = AnchorConfig(enabled=True, local_left=1, local_right=1,
                                   significant_left=1, significant_right=1, atr_period=2,
                                   min_prominence=.1, min_separation=3, reaction_spacing=2,
                                   touch_atr=.05, rejection_atr=.1, min_score=0)

    def analyze(self, bars, count=None, config=None):
        return TrendlineAnchorV1(config or self.config).analyze(
            bars, symbol='EUR/USD', as_of=START + timedelta(hours=count or len(bars)))

    def test_disabled(self):
        self.assertEqual(self.analyze([], config=AnchorConfig())['status'], 'DISABLED')

    def test_atr_reference_and_zero(self):
        values = atr_series([(10, 12, 9, 11), (11, 14, 10, 13), (13, 15, 12, 14)], 2)
        self.assertEqual(values, [None, 3.5, 3.25])
        self.assertEqual(atr_series([(10, 10, 10, 10)] * 3, 2), [None, 0, 0])

    def test_confirmation_and_geometry(self):
        bars = fixture()
        before = self.analyze(bars, 7)
        self.assertFalse(before['candidates'])
        at = self.analyze(bars, 8)
        line = at['candidates'][0]
        self.assertEqual(line['status'], 'CANDIDATE')
        self.assertEqual(line['slope_per_bar'], .5)
        self.assertEqual(line['detected_at'], (START + timedelta(hours=8)).isoformat())
        self.assertEqual(line['independent_rejections'], 0)
        after = self.analyze(bars)
        self.assertEqual(after['status'], 'CONFIRMED')
        self.assertEqual(after['candidates'][0]['independent_rejections'], 1)

    def test_broken_and_no_reconfirmation(self):
        bars = fixture()
        bars[10].close = bars[10].low = 90
        result = self.analyze(bars)
        line = next(c for c in result['candidates'] if c['anchor_a']['candle_index'] == 2 and c['anchor_b']['candle_index'] == 6)
        self.assertEqual(line['status'], 'BROKEN')
        self.assertEqual(line['violations'], 1)

    def test_equal_lows_choose_first(self):
        result = self.analyze(fixture([105, 104, 100, 100, 104, 105]),
                              config=replace(self.config, local_right=2, significant_right=2))
        lows = [p['candle_index'] for p in result['pivots'] if p['type'] == 'LOW' and p['level'] == 'LOCAL']
        self.assertEqual(lows, [2])

    def test_highs_and_falling_resistance(self):
        bars = fixture()
        for bar in bars:
            bar.open, bar.close, bar.high, bar.low = 220-bar.open, 220-bar.close, 220-bar.low, 220-bar.high
        result = self.analyze(bars)
        self.assertEqual(result['candidates'][0]['line_type'], 'FALLING_RESISTANCE')
        self.assertEqual(result['candidates'][0]['status'], 'CONFIRMED')

    def test_separation_flat_and_short(self):
        self.assertFalse(self.analyze(fixture(), config=replace(self.config, min_separation=50))['candidates'])
        self.assertEqual(self.analyze(fixture([105] * 20))['status'], 'NO_VALID_TRENDLINE')
        self.assertIn('Insufficient', self.analyze(fixture([105]))['reason'])

    def test_no_lookahead(self):
        bars = fixture()
        expected = self.analyze(bars[:8], 8)
        bars[-1].close = float('nan')
        self.assertEqual(self.analyze(bars, 8), expected)

    def test_malformed_and_mixed_data(self):
        for attribute, value in [('close', float('nan')), ('instrument', 'XAU/USD'), ('opened_at', START.replace(tzinfo=None))]:
            bars = fixture()
            setattr(bars[-1], attribute, value)
            with self.assertRaises(ValueError):
                self.analyze(bars)
        bars = fixture()
        bars[-1].opened_at = bars[-2].opened_at
        with self.assertRaises(ValueError):
            self.analyze(bars)

    def test_daily_baseline(self):
        rows = candles(0, 16)
        for row in rows[:8]:
            row.close += .5
        self.assertEqual(TimeframeBiasV1('1D').classify(rows), 'SIDEWAYS')
        rows[8].close += .5
        self.assertEqual(TimeframeBiasV1('1D').classify(rows), 'BULLISH')
        self.assertEqual(TimeframeBiasV1('4H').classify(rows), 'NEUTRAL')

    def test_configuration(self):
        for overrides in [dict(atr_period=0), dict(touch_atr=float('nan')), dict(enabled='yes')]:
            with self.assertRaises(ValueError):
                AnchorConfig(**overrides)

    def test_adjacent_touches_are_one_reaction(self):
        bars = fixture()
        bars[10].low = 104
        result = self.analyze(bars)
        line = next(c for c in result['candidates'] if c['anchor_a']['candle_index'] == 2 and c['anchor_b']['candle_index'] == 6)
        self.assertEqual(line['independent_rejections'], 1)

    def test_zero_volatility_has_no_pivots(self):
        bars = fixture()
        for bar in bars:
            bar.open = bar.high = bar.low = bar.close = 100
        result = self.analyze(bars)
        self.assertEqual(result['pivots'], [])
        self.assertEqual(result['status'], 'NO_VALID_TRENDLINE')
