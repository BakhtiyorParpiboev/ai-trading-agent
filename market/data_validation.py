"""Deterministic admission rules for read-only cTrader market data."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from math import isfinite
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from market.bias import validated as validate_ohlc
from scripts.quote_freshness import FreshnessPolicy, evaluate_quote_freshness

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
DURATION_MS = {'M5': 300_000, 'M15': 900_000, 'H1': 3_600_000,
               'H4': 14_400_000, 'D1': 86_400_000}


def utc_ms(value):
    """Convert an aware ISO timestamp to integer UTC milliseconds."""
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError('Timestamp must specify its UTC offset.')
    return (stamp - EPOCH) // timedelta(milliseconds=1)


def utc_label(value):
    return None if value is None else (EPOCH + timedelta(milliseconds=value)).isoformat()


class Status(StrEnum):
    VALID = 'VALID'
    WAITING_FOR_CANDLE = 'WAITING_FOR_CANDLE'
    MISSING_CANDLE = 'MISSING_CANDLE'
    STALE_CANDLE = 'STALE_CANDLE'
    STALE_QUOTE = 'STALE_QUOTE'
    FUTURE_TIMESTAMP = 'FUTURE_TIMESTAMP'
    INVALID_MARKET_DATA = 'INVALID_MARKET_DATA'
    MARKET_CLOSED = 'MARKET_CLOSED'
    CLOCK_SYNC_ERROR = 'CLOCK_SYNC_ERROR'


@dataclass(frozen=True)
class Thresholds:
    candle_grace_s: int
    scan_quote_age_s: int
    retry_s: int
    execution_quote_age_s: int = 3
    future_tolerance_s: int = 1
    missing_history_tolerance: int = 0

    def __post_init__(self):
        for name, value in vars(self).items():
            if type(value) is not int or value < 0 or (name == 'retry_s' and value == 0):
                raise ValueError(f'Invalid validation threshold: {name}.')


DEFAULTS = {
    'M5': Thresholds(10, 5, 2),
    'M15': Thresholds(15, 10, 3),
    'H1': Thresholds(30, 15, 5),
}


@dataclass(frozen=True)
class Override:
    settings: dict
    symbol: str | None = None
    timeframe: str | None = None
    session: str | None = None

    def __post_init__(self):
        if self.timeframe is not None and self.timeframe not in DEFAULTS:
            raise ValueError('Unknown timeframe override.')
        for name in ('symbol', 'session'):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f'Invalid validation override selector: {name}.')
        replace(DEFAULTS['M5'], **self.settings)


@dataclass(frozen=True)
class ClockReading:
    now_ms: int
    synchronized: bool
    offset_ms: float | None


@dataclass(frozen=True)
class Session:
    open_ms: int
    close_ms: int
    name: str


@dataclass(frozen=True)
class Slot:
    open_ms: int
    close_ms: int


@dataclass(frozen=True)
class Calendar:
    verified_from_ms: int
    verified_until_ms: int
    sessions: tuple[Session, ...]
    alignment_seconds: dict
    alignment_timezones: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.verified_from_ms >= self.verified_until_ms:
            raise ValueError('Invalid calendar coverage.')
        end = self.verified_from_ms
        for session in self.sessions:
            if not (end <= session.open_ms < session.close_ms <= self.verified_until_ms):
                raise ValueError('Broker sessions must be ordered, disjoint and inside verified coverage.')
            if not session.name:
                raise ValueError('Broker session needs a name.')
            end = session.close_ms
        for timeframe, seconds in self.alignment_seconds.items():
            if timeframe not in DURATION_MS or type(seconds) is not int or not 0 <= seconds * 1000 < DURATION_MS[timeframe]:
                raise ValueError('Invalid timeframe alignment.')
        for timeframe, name in self.alignment_timezones.items():
            if timeframe not in ("H4", "D1") or timeframe not in self.alignment_seconds:
                raise ValueError('Timezone alignment needs an H4 or D1 offset.')
            try:
                ZoneInfo(name)
            except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
                raise ValueError('Invalid timeframe alignment timezone.') from exc

    def session_at(self, now_ms):
        return next((session for session in self.sessions if session.open_ms <= now_ms < session.close_ms), None)

    def closed_slots(self, timeframe, now_ms, lookback):
        duration = DURATION_MS[timeframe]
        offset = self.alignment_seconds[timeframe] * 1000
        name = self.alignment_timezones.get(timeframe)
        zone = ZoneInfo(name) if name else None

        def boundaries(ms):
            local = (EPOCH + timedelta(milliseconds=ms)).astimezone(zone)
            wall = (local.replace(tzinfo=timezone.utc) - EPOCH) // timedelta(milliseconds=1)
            aligned = (wall - offset) // duration * duration + offset
            result = set()
            # Evaluate both folds and discard nonexistent local boundaries.
            for delta in (-2, -1, 0, 1, 2):
                candidate = (EPOCH + timedelta(milliseconds=aligned + delta * duration)).replace(tzinfo=None)
                for fold in (0, 1):
                    aware = candidate.replace(tzinfo=zone, fold=fold)
                    utc = aware.astimezone(timezone.utc)
                    if utc.astimezone(zone).replace(tzinfo=None) == candidate:
                        result.add((utc - EPOCH) // timedelta(milliseconds=1))
            return result

        def grid(ms):
            if zone is not None:
                return max(value for value in boundaries(ms) if value <= ms)
            return (ms - offset) // duration * duration + offset

        def next_boundary(ms):
            if zone is not None:
                return min(value for value in boundaries(ms) if value > ms)
            return grid(ms) + duration

        slots = []
        last_open = None
        # Include later fragments in the current bucket so a same-bucket break
        # does not make the candle appear complete before trading resumes.
        horizon = next_boundary(now_ms)
        for session in reversed(self.sessions):
            end = min(horizon, session.close_ms)
            if session.open_ms >= end:
                continue
            opened = grid(end - 1)
            earliest = max(grid(session.open_ms), self.verified_from_ms)
            while opened >= earliest:
                if opened != last_open:
                    closed = min(next_boundary(opened), end)
                    if closed <= now_ms:
                        slots.append(Slot(opened, closed))
                    last_open = opened
                if len(slots) == lookback:
                    return tuple(reversed(slots))
                opened = grid(opened - 1)
        return tuple(reversed(slots))


@dataclass(frozen=True)
class Candle:
    open_ms: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    requested_ms: int
    received_ms: int


@dataclass(frozen=True)
class Quote:
    source_ms: int
    bid: float
    ask: float


@dataclass(frozen=True)
class Validation:
    symbol: str
    timeframe: str
    status: Status
    reason: str
    thresholds: Thresholds
    evaluated_ms: int
    clock_offset_ms: float | None
    expected: Slot | None = None
    actual_ms: int | None = None
    quote_age_s: float | None = None
    future_offset_ms: float | None = None
    arrival_delay_ms: int | None = None
    missing_opens: tuple[int, ...] = ()
    duplicate_count: int = 0
    candles: tuple[Candle, ...] = ()

    @property
    def valid(self):
        return self.status == Status.VALID


class MarketDataValidator:
    def __init__(self, calendars, overrides=(), *, thresholds=DEFAULTS):
        self.thresholds = thresholds
        self.calendars = calendars
        # Broad overrides first. Equal specificity keeps file order.
        self.overrides = sorted(overrides, key=lambda rule: sum(
            value is not None for value in (rule.symbol, rule.timeframe, rule.session)))

    def _thresholds(self, symbol, timeframe, session):
        result = self.thresholds[timeframe]
        for rule in self.overrides:
            if ((rule.symbol is None or rule.symbol == symbol)
                    and (rule.timeframe is None or rule.timeframe == timeframe)
                    and (rule.session is None or rule.session == session)):
                result = replace(result, **rule.settings)
        return result

    def validate(self, symbol, timeframe, *, clock, candles=(), quote=None,
                 lookback=1, connected=True, error=None, entry=False, expected_open_ms=None,
                 context_only=False):
        if type(lookback) is not int or lookback <= 0:
            raise ValueError('Lookback must be a positive number of candles.')
        if context_only and (entry or timeframe not in ('H4', 'D1')):
            raise ValueError('Only H4 and D1 trend context can reuse the latest prior-session candle.')
        now = clock.now_ms
        calendar = self.calendars.get(symbol)
        session = calendar.session_at(now) if calendar else None
        limits = self._thresholds(symbol, timeframe, session.name if session else None)
        offset = clock.offset_ms
        if offset is not None and not isfinite(offset):
            offset = None
        tolerance_ms = limits.future_tolerance_s * 1000
        result = Validation(symbol, timeframe, Status.INVALID_MARKET_DATA, '', limits, now, offset)

        def outcome(status, reason, **details):
            return replace(result, status=status, reason=reason, **details)

        if not clock.synchronized or offset is None or abs(offset) > tolerance_ms:
            return outcome(Status.CLOCK_SYNC_ERROR, 'Collector UTC synchronization is unavailable or exceeds tolerance.')
        if calendar is None or timeframe not in calendar.alignment_seconds or not calendar.verified_from_ms <= now < calendar.verified_until_ms:
            return outcome(Status.INVALID_MARKET_DATA, 'Verified broker calendar or timeframe alignment is unavailable.')
        if session is None:
            return outcome(Status.MARKET_CLOSED, 'Symbol is outside its verified broker session.')

        slots = calendar.closed_slots(timeframe, now, lookback)
        result = replace(result, expected=slots[-1] if slots else None)
        if not connected or error:
            return outcome(Status.INVALID_MARKET_DATA, error or 'cTrader connection unavailable.')
        if entry and (not slots or slots[-1].open_ms != expected_open_ms):
            return outcome(Status.STALE_CANDLE, 'The reviewed candle is no longer the latest expected candle.')
        if not slots or (not context_only and slots[-1].close_ms <= session.open_ms):
            return outcome(Status.WAITING_FOR_CANDLE, 'The current session has yet to complete a candle.')
        if len(slots) != lookback:
            return outcome(Status.INVALID_MARKET_DATA, 'Verified calendar does not cover required lookback.')

        freshness = None
        if quote is not None:
            try:
                if type(quote.source_ms) is not int or not (
                    0 < float(quote.bid) <= float(quote.ask) and isfinite(float(quote.ask))
                ):
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                return outcome(Status.INVALID_MARKET_DATA, 'Invalid source timestamp or bid/ask pair.')
            freshness = evaluate_quote_freshness(
                tick_time_msc=quote.source_ms, evaluated_utc_s=now / 1000,
                policy=FreshnessPolicy(
                    limits.execution_quote_age_s if entry else limits.scan_quote_age_s, limits.future_tolerance_s),
                symbol=symbol, mode='live')
            age = freshness['age_seconds']
            result = replace(result, quote_age_s=None if age is None else (now - quote.source_ms) / 1000,
                             future_offset_ms=max(0, quote.source_ms - now))
            if freshness['check'] == 'future_source_timestamp':
                return outcome(Status.FUTURE_TIMESTAMP, freshness['detail'])
            if freshness['check'] not in ('fresh', 'stale'):
                return outcome(Status.INVALID_MARKET_DATA, freshness['detail'])

        def validate_quote():
            if freshness is None:
                return outcome(Status.INVALID_MARKET_DATA, 'No usable paired bid/ask quote.')
            if freshness['check'] == 'stale':
                return outcome(Status.STALE_QUOTE, freshness['detail'])
            return outcome(Status.VALID, 'Required market data is valid.')

        if entry:
            return validate_quote()

        expected = {slot.open_ms: slot for slot in slots}
        received = {}
        duplicates = 0
        actual = None
        for candle in candles:
            timestamps = (candle.open_ms, candle.requested_ms, candle.received_ms)
            if any(type(value) is not int or value <= 0 for value in timestamps) or candle.requested_ms > candle.received_ms:
                return outcome(Status.INVALID_MARKET_DATA, 'Invalid candle open, request or receipt timestamp.')
            future_ms = max(timestamps) - now
            if future_ms > tolerance_ms:
                return outcome(Status.FUTURE_TIMESTAMP, 'Candle timestamp exceeds future tolerance.', future_offset_ms=future_ms)
            slot = expected.get(candle.open_ms)
            if slot is None or candle.requested_ms < slot.close_ms:
                # A historical request started before the broker close cannot
                # prove the row was completed, even if the response crossed it.
                if candle.open_ms + DURATION_MS[timeframe] <= now and candle.requested_ms >= candle.open_ms + DURATION_MS[timeframe]:
                    actual = max(actual or candle.open_ms, candle.open_ms)
                    if slot is None and candle.open_ms > slots[0].open_ms:
                        return outcome(Status.INVALID_MARKET_DATA, 'Completed candle is outside the broker candle grid.',
                                       actual_ms=actual)
                continue
            if candle.received_ms > now:
                continue
            actual = max(actual or candle.open_ms, candle.open_ms)
            try:
                if type(candle.tick_volume) is not int or candle.tick_volume <= 0:
                    raise ValueError
                prices = validate_ohlc((candle,))[0]
            except (TypeError, ValueError, OverflowError):
                return outcome(Status.INVALID_MARKET_DATA, 'Invalid completed candle prices or tick volume.', actual_ms=actual)
            previous = received.get(candle.open_ms)
            if previous:
                duplicates += 1
                if (prices, candle.tick_volume) != previous[1]:
                    return outcome(Status.INVALID_MARKET_DATA, 'Conflicting duplicate candle.', actual_ms=actual,
                                   duplicate_count=duplicates)
                candle = min(candle, previous[0], key=lambda row: row.received_ms)
            received[candle.open_ms] = candle, (prices, candle.tick_volume)

        missing = tuple(opened for opened in expected if opened not in received)
        latest = slots[-1]
        result = replace(result, actual_ms=actual, duplicate_count=duplicates, missing_opens=missing)
        if latest.open_ms not in received:
            waiting = now - latest.close_ms <= limits.candle_grace_s * 1000
            return outcome(Status.WAITING_FOR_CANDLE if waiting else Status.MISSING_CANDLE,
                           'The latest expected completed candle has yet to arrive.')
        newest = received[latest.open_ms][0]
        result = replace(result, arrival_delay_ms=newest.received_ms - latest.close_ms)
        if len(missing) > limits.missing_history_tolerance:
            return outcome(Status.MISSING_CANDLE, 'Required historical candles are missing inside broker sessions.')
        checked = validate_quote()
        if checked.valid or checked.status == Status.STALE_QUOTE:
            return replace(checked, candles=tuple(received[key][0] for key in expected if key in received))
        return checked
