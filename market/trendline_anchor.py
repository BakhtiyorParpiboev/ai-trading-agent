"""Opt-in, read-only trendline diagnostics using confirmed historical pivots."""
from dataclasses import asdict, dataclass
from datetime import timedelta
from itertools import combinations
from math import isfinite

from market.bias import validated

DURATIONS = {'15M': 15, '1H': 60, '4H': 240, '1D': 1440}


@dataclass(frozen=True)
class AnchorConfig:
    enabled: bool = False
    history: int = 500
    local_left: int = 5
    local_right: int = 5
    significant_left: int = 10
    significant_right: int = 10
    atr_period: int = 14
    min_prominence: float = 1.0
    touch_atr: float = .5
    break_atr: float = .5
    rejection_atr: float = .25
    min_separation: int = 10
    reaction_spacing: int = 5
    confirmations: int = 1
    reaction_cap: int = 3
    max_candidates: int = 20
    min_score: float = 0.0
    significance_weight: float = 1.0
    separation_weight: float = .02
    reaction_weight: float = 2.0
    rejection_weight: float = 1.0
    violation_weight: float = 5.0
    age_weight: float = .01
    distance_weight: float = .1
    penetration_weight: float = 1.0

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError('enabled must be boolean')
        integers = ('history', 'local_left', 'local_right', 'significant_left',
                    'significant_right', 'atr_period', 'min_separation',
                    'reaction_spacing', 'confirmations', 'reaction_cap', 'max_candidates')
        for name in integers:
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} must be a positive integer')
        for name, value in asdict(self).items():
            if name not in integers and name != 'enabled':
                if not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                    raise ValueError(f'{name} must be finite and nonnegative')
        if self.significant_left < self.local_left or self.significant_right < self.local_right:
            raise ValueError('Significant pivot windows must cover local windows')
        if self.history < max(self.atr_period, self.significant_left + self.significant_right + 1):
            raise ValueError('History is too short for configured indicators')


def atr_series(rows, period):
    """Wilder ATR seeded by period true ranges, including first candle range."""
    result = [None] * len(rows)
    ranges = []
    for index, (_, high, low, _) in enumerate(rows):
        previous_close = rows[index - 1][3] if index else rows[index][3]
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
        if index == period - 1:
            result[index] = sum(ranges) / period
        elif index >= period:
            result[index] = result[index - 1] + (ranges[-1] - result[index - 1]) / period
    return result


class TrendlineAnchorV1:
    def __init__(self, config=None):
        self.config = config or AnchorConfig()

    def analyze(self, candles, *, symbol, timeframe='1H', as_of):
        cfg = self.config
        output = dict(symbol=symbol, timeframe=timeframe, algorithm='TrendlineAnchorV1',
                      config=asdict(cfg), status='DISABLED', pivots=[], candidates=[])
        if not cfg.enabled:
            return output
        if timeframe not in DURATIONS:
            raise ValueError('Unsupported timeframe')
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError('Evaluation timestamp must be timezone aware')
        duration = timedelta(minutes=DURATIONS[timeframe])
        completed = []
        previous = None
        for index, candle in enumerate(candles):
            timestamp = candle.opened_at
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError('Candle timestamps must be timezone aware')
            if previous is not None and timestamp - previous < duration:
                raise ValueError('Candles must be ordered, unique and non-overlapping')
            previous = timestamp
            if getattr(candle, 'instrument', symbol) != symbol or getattr(candle, 'timeframe', timeframe) != timeframe:
                raise ValueError('Mixed instrument or timeframe')
            if timestamp + duration <= as_of:
                completed.append((index, candle))
        completed = completed[-cfg.history:]
        bars = [candle for _, candle in completed]
        try:
            rows = validated(bars)
        except (TypeError, AttributeError, OverflowError) as error:
            raise ValueError('Missing or invalid OHLC data') from error
        output.update(status='NO_VALID_TRENDLINE', evaluated_at=as_of.isoformat(),
                      reason='No candidate satisfies the configured requirements.',
                      timestamp_gaps=sum(b.opened_at - a.opened_at != duration for a, b in zip(bars, bars[1:])))
        if len(rows) < max(cfg.atr_period, cfg.significant_left + cfg.significant_right + 1):
            output['reason'] = 'Insufficient completed candle history.'
            return output
        atr = atr_series(rows, cfg.atr_period)
        pivots = []
        for level, left, right in [('LOCAL', cfg.local_left, cfg.local_right),
                                   ('SIGNIFICANT', cfg.significant_left, cfg.significant_right)]:
            for index in range(left, len(rows) - right):
                if not atr[index]:
                    continue
                for kind, column, direction in [('HIGH', 1, 1), ('LOW', 2, -1)]:
                    value = rows[index][column] * direction
                    before = [row[column] * direction for row in rows[index - left:index]]
                    after = [row[column] * direction for row in rows[index + 1:index + right + 1]]
                    if value <= max(before) or value < max(after) or value <= min(after):
                        continue
                    prominence = min(value - min(before), value - min(after)) / atr[index]
                    if prominence < cfg.min_prominence:
                        continue
                    pivots.append(dict(candle_index=completed[index][0], window_index=index,
                                       timestamp=bars[index].opened_at.isoformat(), price=rows[index][column],
                                       type=kind, level=level, significance=prominence,
                                       confirmation_index=index + right,
                                       confirmed_at=(bars[index + right].opened_at + duration).isoformat()))
        output['pivots'] = pivots
        candidates = []
        significant = [pivot for pivot in pivots if pivot['level'] == 'SIGNIFICANT']
        for a, b in combinations(significant, 2):
            if a['type'] != b['type'] or b['window_index'] - a['window_index'] < cfg.min_separation:
                continue
            direction = 1 if a['type'] == 'LOW' else -1
            if direction * (b['price'] - a['price']) <= 0:
                continue
            candidate = self._evaluate(a, b, direction, rows, atr, bars, duration)
            if candidate is not None:
                candidates.append(candidate)
        candidates.sort(key=lambda item: (-item['score'], item['anchor_a']['timestamp'], item['anchor_b']['timestamp']))
        valid = [item for item in candidates if item['status'] != 'BROKEN' and item['score'] >= cfg.min_score]
        # Keep the selected valid line visible even when broken diagnostics rank highly.
        ordered = valid + [item for item in candidates if item not in valid]
        output['candidates'] = ordered[:cfg.max_candidates]
        if valid:
            output.update(status=valid[0]['status'], reason=valid[0]['reason'])
        return output

    def _evaluate(self, a, b, direction, rows, atr, bars, duration):
        cfg = self.config
        start, end = a['window_index'], b['window_index']
        slope = (b['price'] - a['price']) / (end - start)
        available = max(a['confirmation_index'], b['confirmation_index'])
        violations, reactions = [], []
        rejection = penetration = 0.0
        away = True
        last_reaction = available - cfg.reaction_spacing
        for index in range(start + 1, len(rows)):
            line = a['price'] + slope * (index - start)
            scale = atr[index]
            if not scale:
                continue
            close_distance = direction * (rows[index][3] - line) / scale
            if close_distance < -cfg.break_atr:
                if index <= end:
                    return None
                violations.append(index)
            extreme = rows[index][2 if direction == 1 else 1]
            extreme_distance = direction * (extreme - line) / scale
            if index < end:
                penetration += max(0, -extreme_distance)
            if index <= available or violations:
                continue
            if abs(extreme_distance) > cfg.touch_atr:
                away = True
            elif away and index - last_reaction >= cfg.reaction_spacing and close_distance >= cfg.rejection_atr:
                reactions.append(index)
                rejection += close_distance
                last_reaction, away = index, False
        line_now = a['price'] + slope * (len(rows) - 1 - start)
        distance = abs(rows[-1][3] - line_now) / atr[-1] if atr[-1] else 0
        features = dict(significance=min(a['significance'], b['significance']), separation=end - start,
                        reaction=min(len(reactions), cfg.reaction_cap),
                        rejection=min(rejection, cfg.reaction_cap), violation=len(violations),
                        age=len(rows) - 1 - end, distance=distance, penetration=penetration / (end - start))
        score = sum(features[name] * getattr(cfg, f'{name}_weight') for name in ('significance', 'separation', 'reaction', 'rejection'))
        score -= sum(features[name] * getattr(cfg, f'{name}_weight') for name in ('violation', 'age', 'distance', 'penetration'))
        status = 'CANDIDATE'
        if len(reactions) >= cfg.confirmations:
            status = 'CONFIRMED'
        if violations:
            status = 'BROKEN'
        return dict(status=status, line_type='RISING_SUPPORT' if direction == 1 else 'FALLING_RESISTANCE',
                    anchor_a=a, anchor_b=b, slope_per_bar=slope, projected_price=line_now,
                    detected_at=(bars[available].opened_at + duration).isoformat(),
                    independent_rejections=len(reactions), reaction_times=[(bars[i].opened_at + duration).isoformat() for i in reactions],
                    violations=len(violations), first_violation_at=(bars[violations[0]].opened_at + duration).isoformat() if violations else None,
                    score=score, features=features,
                    reason=f'{status}: {len(reactions)} independent reactions and {len(violations)} buffered close violations.')
