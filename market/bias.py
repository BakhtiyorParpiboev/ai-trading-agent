"""Deterministic bias classifiers. Input candles must be chronological and closed."""
from dataclasses import dataclass
from math import isfinite
import logging

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BiasConfig:
    er_fast: int = 20
    er_slow: int = 50
    ema_period: int = 50
    slope_period: int = 5
    adx_period: int = 14
    er_fast_threshold: float = .30
    er_slow_threshold: float = .10
    sideways_er_fast: float = .30
    sideways_er_slow: float = .10
    adx_threshold: float = 20
    strong_adx_threshold: float = 25

    def __post_init__(self):
        for name in ('er_fast', 'er_slow', 'ema_period', 'slope_period', 'adx_period'):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} must be a positive integer')
        for name in ('er_fast_threshold', 'er_slow_threshold', 'sideways_er_fast', 'sideways_er_slow'):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f'{name} must be between zero and one')
        if not 0 <= self.adx_threshold <= self.strong_adx_threshold <= 100:
            raise ValueError('Invalid ADX thresholds')


def validated(candles):
    rows = []
    for candle in candles:
        values = tuple(float(getattr(candle, name)) for name in ('open', 'high', 'low', 'close'))
        o, h, l, c = values
        if not all(isfinite(v) and v > 0 for v in values) or not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError('Invalid or missing OHLC data')
        rows.append(values)
    return rows


def signed_er(closes, period):
    window = closes[-period - 1:]
    distance = sum(abs(b - a) for a, b in zip(window, window[1:]))
    return (window[-1] - window[0]) / distance if distance else 0.0


def ema_series(closes, period):
    result = [sum(closes[:period]) / period]
    alpha = 2 / (period + 1)
    for close in closes[period:]:
        result.append(result[-1] + alpha * (close - result[-1]))
    return result


def directional_index(rows, period):
    changes = []
    for previous, current in zip(rows, rows[1:]):
        _, h, l, _ = current
        _, ph, pl, pc = previous
        up, down = h - ph, pl - l
        changes.append((max(h - l, abs(h - pc), abs(l - pc)),
                        up if up > down and up > 0 else 0,
                        down if down > up and down > 0 else 0))
    totals = [sum(row[i] for row in changes[:period]) for i in range(3)]
    dx = []
    for index in range(period - 1, len(changes)):
        if index >= period:
            totals = [old - old / period + new for old, new in zip(totals, changes[index])]
        tr, plus, minus = totals
        plus_di = 100 * plus / tr if tr else 0.0
        minus_di = 100 * minus / tr if tr else 0.0
        dx.append(100 * abs(plus_di - minus_di) / (plus_di + minus_di) if plus_di + minus_di else 0.0)
    adx = sum(dx[:period]) / period
    for value in dx[period:]:
        adx += (value - adx) / period
    return adx, plus_di, minus_di


class MarketBiasV1:
    def classify(self, candles):
        rows = validated(candles)
        if len(rows) < 100:
            return 'NEUTRAL'
        bullish = sum(c > o for o, _, _, c in rows[-100:])
        bearish = sum(c < o for o, _, _, c in rows[-100:])
        if bullish > 65:
            return 'BULLISH'
        if bearish > 65:
            return 'BEARISH'
        return 'SIDEWAYS'


class MarketBiasV2:
    def __init__(self, config=None):
        self.config = config or BiasConfig()

    def classify(self, candles):
        rows = validated(candles)
        cfg = self.config
        required = max(cfg.er_fast + 1, cfg.er_slow + 1,
                       cfg.ema_period + cfg.slope_period, 2 * cfg.adx_period)
        if len(rows) < required:
            return self._result('NEUTRAL', {}, 'Insufficient completed candle history.')
        closes = [row[3] for row in rows]
        fast, slow = signed_er(closes, cfg.er_fast), signed_er(closes, cfg.er_slow)
        ema = ema_series(closes, cfg.ema_period)
        slope = ema[-1] - ema[-1 - cfg.slope_period]
        adx, plus, minus = directional_index(rows, cfg.adx_period)
        indicators = dict(signed_er_fast=fast, signed_er_slow=slow, adx=adx,
                          plus_di=plus, minus_di=minus, ema=ema[-1], ema_slope=slope,
                          price_above_ema=closes[-1] > ema[-1],
                          trend_strength='STRONG' if adx > cfg.strong_adx_threshold else 'POTENTIAL' if adx >= cfg.adx_threshold else 'WEAK')
        if fast > cfg.er_fast_threshold and slow > cfg.er_slow_threshold and adx > cfg.adx_threshold and closes[-1] > ema[-1] and slope > 0:
            return self._result('BULLISH', indicators, 'Positive efficiency, price above rising EMA and confirmed ADX.')
        if fast < -cfg.er_fast_threshold and slow < -cfg.er_slow_threshold and adx > cfg.adx_threshold and closes[-1] < ema[-1] and slope < 0:
            return self._result('BEARISH', indicators, 'Negative efficiency, price below falling EMA and confirmed ADX.')
        if abs(fast) < cfg.sideways_er_fast and abs(slow) < cfg.sideways_er_slow and adx < cfg.adx_threshold:
            return self._result('SIDEWAYS', indicators, 'Weak directional efficiency and weak ADX.')
        return self._result('NEUTRAL', indicators, 'Indicators disagree or confirmation is insufficient.')

    def _result(self, bias, indicators, reason):
        logger.debug('MarketBiasV2 %s: %s %s', bias, reason, indicators)
        return dict(bias_v2=bias, regime={'BULLISH': 'TRENDING', 'BEARISH': 'TRENDING', 'SIDEWAYS': 'RANGING', 'NEUTRAL': 'TRANSITION'}[bias], indicators=indicators, reason=reason)
