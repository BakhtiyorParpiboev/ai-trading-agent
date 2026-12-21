"""One frozen, reviewer-selected H1 continuation line per replay decision."""
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import json
from uuid import NAMESPACE_URL, uuid5

from market.instruments import INSTRUMENTS
from market.bias import MarketBiasV2
from market.data_validation import (
    DEFAULTS, MarketDataValidator, Status, utc_label,
)
from market.models import Proposal

VERSION = 'v2-h1-line-zone/1'
HISTORY = 100
# Explicit replay policy only. No H4/D1 defaults for the live diagnostics.
REPLAY_LIMITS = {**DEFAULTS, 'H4': DEFAULTS['H1'], 'D1': DEFAULTS['H1']}


@dataclass(frozen=True)
class FrozenLine:
    direction: str
    first_ms: int
    second_ms: int
    frozen_ms: int
    half_width: str
    volume_window: int
    volume_multiple: str
    pivot_bars: int = 2

    def __post_init__(self):
        if self.direction not in Proposal.Direction.values:
            raise ValueError('Expected LONG or SHORT.')
        if any(type(n) is not int or n <= 0 for n in (
                self.first_ms, self.second_ms, self.frozen_ms, self.volume_window, self.pivot_bars)):
            raise ValueError('Positive integer timestamps and windows required.')
        if not self.first_ms < self.second_ms < self.frozen_ms or self.volume_window >= HISTORY:
            raise ValueError('Invalid anchor order or volume window.')
        if Fraction(str(self.half_width)) <= 0 or Fraction(str(self.volume_multiple)) <= 1:
            raise ValueError('Require positive zone width and above-average volume.')


def evaluate(rows, slots, line):
    """Reflect shorts into long coordinates. Use exact prices at strict edges."""
    sign = 1 if line.direction == 'LONG' else -1

    def price(value):
        return sign * Fraction(str(value))

    extremes = [price(c.high if sign == 1 else c.low) for c in rows]
    times = [c.open_ms for c in rows]
    anchors = []
    radius = line.pivot_bars
    for stamp in (line.first_ms, line.second_ms):
        i = times.index(stamp)
        if i < radius or i + radius >= len(rows) - 1 or slots[i + radius].close_ms > line.frozen_ms:
            raise ValueError('Pivot was not confirmed before freeze.')
        if any(extremes[j] >= extremes[i] for j in range(i-radius, i+radius+1) if j != i):
            raise ValueError('Anchor must be a unique local wick extreme.')
        anchors.append(dict(index=i, open_ms=stamp, price=float(sign * extremes[i]),
                            confirmed_ms=slots[i + radius].close_ms))

    a, b = (anchor['index'] for anchor in anchors)
    slope = (extremes[b] - extremes[a]) / (b - a)
    if slope >= 0 or line.frozen_ms > rows[-1].open_ms:
        raise ValueError('Wrong line slope or late freeze.')
    width = Fraction(str(line.half_width))

    def level(i):
        return extremes[a] + slope * (i - a)

    for i in range(a + 1, len(rows) - 1):
        if price(rows[i].close) > level(i) + width:
            return 'prior close invalidated line', None

    bar = rows[-1]
    center = level(len(rows)-1)
    o, c = price(bar.open), price(bar.close)
    if o > center - width or c <= center + width:
        return 'no full body crossing', None
    wick = extremes[-1] - c
    if wick > c - o:
        return 'directional wick exceeds body', None
    previous = rows[-1-line.volume_window:-1]
    mean = Fraction(sum(row.tick_volume for row in previous), len(previous))
    if bar.tick_volume < mean * Fraction(str(line.volume_multiple)):
        return 'insufficient relative tick volume', None
    return 'pending review', dict(
        anchors=anchors, lower=float(sign * center - width), upper=float(sign * center + width),
        body=float(c-o), directional_wick=float(wick), trigger=asdict(bar),
        volume_type='tick activity', comparison_mean=float(mean),
        comparison_start_ms=previous[0].open_ms, volume_passed=True,
    )


def candle_values(series):
    fields = ('open_ms', 'open', 'high', 'low', 'close', 'tick_volume')
    return [tuple(bar[k] for k in fields) for bar in series['candles']]


def scan_replay(*, symbol, feed, calendar, clock, quote, candles, line):
    """Validate a single snapshot, then atomically journal a pending proposal."""
    if symbol not in INSTRUMENTS or not isinstance(feed, str) or not feed.strip():
        raise ValueError('Expected MVP symbol and feed identifier.')
    if type(clock.now_ms) is not int or clock.synchronized is not True:
        raise ValueError('A synchronized replay cutoff is required.')
    if quote.source_ms > clock.now_ms:
        raise ValueError('Quote is beyond the replay cutoff.')
    feed = feed.strip()
    gate = MarketDataValidator({symbol: calendar}, thresholds=REPLAY_LIMITS)
    checks = {}
    for tf in ('M5', 'H1', 'H4', 'D1'):
        check = gate.validate(symbol, tf, clock=clock, quote=quote,
                              candles=candles.get(tf, ()), lookback=1 if tf == 'M5' else HISTORY)
        if not check.valid and check.status != Status.STALE_QUOTE:
            raise ValueError(f'{tf} {check.status}: {check.reason}')
        checks[tf] = check
    signal = checks['H1'].expected.close_ms
    if any(checks[tf].expected.close_ms > signal for tf in ('H4', 'D1')):
        raise ValueError('Context closed after signal.')
    classifier = MarketBiasV2()
    bias = {tf: classifier.classify(checks[tf].candles) for tf in ('H4', 'D1')}
    wanted = 'BULLISH' if line.direction == 'LONG' else 'BEARISH'
    opposing = 'BEARISH' if line.direction == 'LONG' else 'BULLISH'
    if bias['H4']['bias_v2'] != wanted or bias['D1']['bias_v2'] == opposing:
        return 'blocked by context', None
    slots = calendar.closed_slots('H1', clock.now_ms, HISTORY)
    reason, evidence = evaluate(checks['H1'].candles, slots, line)
    if evidence is None:
        return reason, None
    evidence.update(
        mode='replay', feed=feed, symbol=symbol, rule_version=VERSION, line=asdict(line),
        bias_config=asdict(classifier.config), calendar=asdict(calendar), clock=asdict(clock),
        signal_ms=signal, evaluated_ms=clock.now_ms, bias=bias, quote=asdict(quote),
        series={tf: dict(status=check.status.value, thresholds=asdict(check.thresholds),
                         close_ms=check.expected.close_ms,
                         duplicates=check.duplicate_count, candles=[asdict(c) for c in check.candles])
                for tf, check in checks.items()},
    )
    key = json.dumps(['replay', feed, symbol, VERSION, signal, line.direction])
    proposal, created = Proposal.objects.get_or_create(
        pk=uuid5(NAMESPACE_URL, key),
        defaults=dict(instrument=INSTRUMENTS[symbol], setup_timeframe='1H', trigger_timeframe='1H',
                      direction=line.direction, proposed_at=datetime.fromisoformat(utc_label(signal)),
                      rule_version=VERSION, confirmation_status=Proposal.Confirmation.PENDING,
                      entry_price=Decimal(str(checks['H1'].candles[-1].close)), evidence=evidence))
    if not created:
        # Receipt timestamps and quotes may change on retry. Never overwrite the
        # original snapshot or silently attribute it to a revised line or bar.
        original = proposal.evidence
        if original['line'] != evidence['line']:
            raise ValueError('Existing signal has different frozen settings.')
        for tf in ('H1', 'H4', 'D1'):
            if candle_values(original['series'][tf]) != candle_values(evidence['series'][tf]):
                raise ValueError(f'Existing signal has revised {tf} candles.')
    return ('created' if created else 'existing'), proposal
