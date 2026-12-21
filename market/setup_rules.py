"""Completed-bar rules shared by the two replay setups."""

from datetime import datetime, timezone
from fractions import Fraction
from statistics import median
from zoneinfo import ZoneInfo

from market.bias import MarketBiasV2
from market.data_validation import utc_ms

LIMITS = {"M15": (12, 64), "H1": (8, 48), "H4": (6, 30)}
ZONES = {"London": "Europe/London", "New York": "America/New_York"}
RESERVED = (utc_ms("2026-11-23T00:00Z"), utc_ms("2026-12-19T00:00Z"))

UNSEEN = (
    (utc_ms("2026-12-21T00:00Z"), utc_ms("2026-12-28T00:00Z")),
    (utc_ms("2027-01-04T00:00Z"), utc_ms("2027-01-18T00:00Z")),
)
RISK_BPS = {"M5": 10, "M15": 20, "H1": 40}


def risk_budget(balance, timeframe):
    """Maximum planned cash loss including fees, before size rounding."""
    if timeframe not in RISK_BPS or num(balance) <= 0:
        raise ValueError("Invalid entry timeframe or balance")
    return num(balance) * RISK_BPS[timeframe] / 10000


def num(x):
    return Fraction(str(x))


def atr(rows):
    if len(rows) < 15:
        raise ValueError("ATR needs 14 completed ranges and a prior close.")
    return (
        sum(
            max(num(c.high), num(p.close)) - min(num(c.low), num(p.close))
            for p, c in zip(rows[-15:-1], rows[-14:])
        )
        / 14
    )


def pivots(rows, sign):
    prices = [num(c.high) if sign == 1 else -num(c.low) for c in rows]
    return [
        (i, prices[i])
        for i in range(2, len(rows) - 2)
        if all(prices[i] > prices[j] for j in (i - 2, i - 1, i + 1, i + 2))
    ]


def trend(rows):
    bias = MarketBiasV2().classify(rows[-100:])["bias_v2"]
    highs, lows = pivots(rows[-100:], 1), pivots(rows[-100:], -1)
    if min(len(highs), len(lows)) < 2:
        return None
    for sign, label, protected in ((1, "BULLISH", lows), (-1, "BEARISH", highs)):
        if (
            bias == label
            and sign * (highs[-1][1] - highs[-2][1]) > 0
            and sign * (lows[-1][1] - lows[-2][1]) < 0
        ):
            i, value = protected[-1]
            if all(sign * num(c.close) >= -value for c in rows[-100:][i + 1 :]):
                return dict(sign=sign, protected=str(-sign * value), bias=bias)
    return None


def line_zone(rows, start, sign):
    width = atr(rows) * num("0.15")
    points = [(i, p) for i, p in pivots(rows, sign) if i >= start]
    if not points or points[0][0] != start:
        raise ValueError("Pullback origin must be a confirmed wick pivot.")
    a, first = points[0]
    choices = []
    for b, second in points[1:]:
        if second >= first:
            continue
        slope = (second - first) / (b - a)
        if any(
            sign * num(rows[i].close) > first + slope * (i - a) + width for i in range(a + 1, len(rows))
        ):
            continue
        touches = [i for i, p in points if i > b and abs(p - first - slope * (i - a)) <= width]
        choices.append((len(touches), -b, slope, touches))
    if not choices:
        raise ValueError("No intact two-pivot line.")
    score, neg_b, slope, touches = max(choices)
    return dict(
        first=str(first),
        slope=str(slope),
        width=str(width),
        sign=sign,
        reactions=score + 2,
        anchors=[rows[i].open_ms for i in (a, -neg_b)],
        extra=[rows[i].open_ms for i in touches],
    )


def range_zone(rows, start, tf):
    bars = rows[start:]
    minimum, maximum = LIMITS[tf]
    if not minimum <= len(bars) <= maximum:
        raise ValueError("Range age outside limits.")
    lo, hi = min(num(c.low) for c in bars), max(num(c.high) for c in bars)
    width = atr(rows) * num("0.15")
    if width <= 0 or hi - lo <= 2 * width:
        raise ValueError("Overlapping boundaries.")
    result = dict(low=str(lo), high=str(hi), width=str(width))
    for name, sign, edge in [("support", -1, -lo), ("resistance", 1, hi)]:
        hits = []
        for i, c in enumerate(bars):
            wick = num(c.high) if sign == 1 else -num(c.low)
            if wick >= edge - width and sign * num(c.close) < edge - width:
                if not hits or (
                    i - hits[-1] >= 3
                    and any(sign * num(x.close) < edge - width for x in bars[hits[-1] + 1 : i])
                ):
                    hits.append(i)
        if len(hits) < 2:
            raise ValueError("Insufficient independent reactions at " + name)
        result[name] = [bars[i].open_ms for i in hits]
    return result


def crosses(bar, sign, near, far):
    o, c = sign * num(bar.open), sign * num(bar.close)
    wick = (num(bar.high) if sign == 1 else -num(bar.low)) - c
    return o <= near and c > far and c > o and wick <= c - o


def comparable(rows, session, stamp):
    zone = ZoneInfo(ZONES[session])

    def local(ms):
        return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(zone)

    target = local(stamp)
    days = {}
    for c in rows:
        t = local(c.open_ms)
        if t.date() < target.date() and t.time() == target.time():
            days.setdefault(t.date(), c)
    return list(days.values())[-20:]


def volume(rows, session):
    bar = rows[-1]
    sample = comparable(rows[:-1], session, bar.open_ms)
    if len(sample) != 20:
        raise ValueError("Need 20 earlier trading days at this local hour.")
    baseline = median([num(c.tick_volume) for c in sample])
    ratio = bar.tick_volume / baseline
    return dict(
        rvol=float(ratio),
        median=float(baseline),
        exceptional=ratio >= 2,
        sample=[c.open_ms for c in sample],
        passes={m: ratio >= num(m) for m in ("1.3", "1.5")},
    )


def spread_gate(quote, history, session, now):
    """Use one paired sample per earlier trading day at the same local minute."""
    current = num(quote.ask) - num(quote.bid)
    if current < 0 or num(quote.bid) <= 0 or not 0 <= now - quote.source_ms <= 3000:
        return dict(status="BLOCK_QUOTE")
    zone = ZoneInfo(ZONES[session])
    t = datetime.fromtimestamp(quote.source_ms / 1000, zone)
    samples = {}
    for q in sorted(history, key=lambda q: q.source_ms):
        d = datetime.fromtimestamp(q.source_ms / 1000, zone)
        if d.date() < t.date() and (d.hour, d.minute) == (t.hour, t.minute):
            if num(q.ask) > num(q.bid) > 0:
                samples.setdefault(d.date(), num(q.ask) - num(q.bid))
    if len(samples) < 20:
        return dict(status="BLOCK_HISTORY")
    base = median(list(samples.values())[-20:])
    ratio = current / base
    return dict(
        status="BLOCK" if ratio > 2 else "REVIEW" if ratio > num("1.5") else "NORMAL",
        ratio=float(ratio),
        median=float(base),
    )


def partition(start, end, plan):
    a, b = plan["validation_ms"], plan["test_ms"]
    if not start <= end or not a < b:
        raise ValueError("Invalid chronological split.")
    if start < RESERVED[1] and end >= RESERVED[0]:
        raise ValueError("Exposed reservation is quarantined from all evaluation.")
    for left, right in UNSEEN:
        if start < right and end >= left:
            if start < left or end >= right or start < b:
                raise ValueError("Unseen windows must stay intact and test-only.")
            return "test"
    if start >= b:
        raise ValueError("Outside the preregistered independent test windows.")
    for name, right in [("development", a), ("validation", b)]:
        if start < right:
            if end >= right:
                raise ValueError("Window crosses an evaluation boundary.")
            return name
