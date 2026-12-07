from types import SimpleNamespace
from unittest import TestCase
from market.bias import BiasConfig, MarketBiasV1, MarketBiasV2, signed_er, ema_series, directional_index, validated


def candles(direction=1, count=120):
    return [SimpleNamespace(open=200 + direction * i, close=200 + direction * (i + 1),
                            high=max(200 + direction * i, 200 + direction * (i + 1)) + 1,
                            low=min(200 + direction * i, 200 + direction * (i + 1)) - 1) for i in range(count)]


class BiasTests(TestCase):
    def test_reference_calculations(self):
        self.assertAlmostEqual(signed_er([1, 3, 2, 4], 3), 3 / 5)
        self.assertEqual(ema_series([1, 2, 3, 4, 5], 3), [2, 3, 4])
        adx, plus, minus = directional_index(validated(candles()), 14)
        self.assertAlmostEqual(adx, 100)
        self.assertAlmostEqual(plus, 100 / 3)
        self.assertEqual(minus, 0)

    def test_trends(self):
        for direction, expected in [(1, 'BULLISH'), (-1, 'BEARISH')]:
            self.assertEqual(MarketBiasV1().classify(candles(direction)), expected)
            self.assertEqual(MarketBiasV2().classify(candles(direction))['bias_v2'], expected)

    def test_flat_and_short_history(self):
        self.assertEqual(MarketBiasV2().classify(candles(0))['bias_v2'], 'SIDEWAYS')
        self.assertEqual(MarketBiasV2().classify([])['bias_v2'], 'NEUTRAL')

    def test_v1_strict_threshold(self):
        rows = candles(0, 100)
        for row in rows[:65]:
            row.close += .5
        self.assertEqual(MarketBiasV1().classify(rows), 'SIDEWAYS')
        rows[65].close += .5
        self.assertEqual(MarketBiasV1().classify(rows), 'BULLISH')

    def test_invalid_data_and_configuration(self):
        rows = candles()
        rows[-1].close = float('nan')
        with self.assertRaises(ValueError):
            MarketBiasV2().classify(rows)
        with self.assertRaises(ValueError):
            BiasConfig(ema_period=0)

    def test_prefix_is_causal(self):
        rows = candles()
        before = MarketBiasV2().classify(rows[:100])
        rows[-1].close = 9999
        self.assertEqual(MarketBiasV2().classify(rows[:100]), before)
