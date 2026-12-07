"""Timeframe-specific baseline adapter without changing existing bias classes."""
from market.bias import MarketBiasV1, validated


class TimeframeBiasV1:
    def __init__(self, timeframe):
        if timeframe not in ('15M', '1H', '4H', '1D'):
            raise ValueError('Unsupported timeframe')
        self.timeframe = timeframe
        self.required_history = 16 if timeframe == '1D' else 100

    def classify(self, candles):
        if self.timeframe != '1D':
            return MarketBiasV1().classify(candles)
        rows = validated(candles)
        if len(rows) < 16:
            return 'NEUTRAL'
        recent = rows[-16:]
        if sum(c > o for o, _, _, c in recent) > 8:
            return 'BULLISH'
        if sum(c < o for o, _, _, c in recent) > 8:
            return 'BEARISH'
        return 'SIDEWAYS'
