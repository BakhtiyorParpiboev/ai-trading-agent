"""Evaluate MT5 demo quote freshness for the FQ-01 feed-quality check.

This module decides whether a captured quote is fresh enough to authorize a
scan that requires a fresh quote. It implements the contract rule for FQ-01:
measure age from the source event timestamp (not the last receipt or
heartbeat), flag missing or invalid timestamps and timestamps too far in the
future, and treat an old quote as unable to authorize a fresh-quote scan.

The freshness limit and future-clock tolerance are not decided for the pilot
(see docs/feed-quality-contract.md "Open settings" and the open FQ-01 item in
docs/review-required.md about the broker clock offset). They are therefore
caller-supplied parameters, not hard-coded production defaults. The source
timestamp offset is also explicit, because the OANDA demo tick time basis
(UTC+02:00 / UTC+03:00) is still being verified against the demo feed.
"""

from dataclasses import dataclass
from math import isfinite


# Raw MT5 tick timestamps (SymbolInfoTick.time_msc) are milliseconds since the
# Unix epoch in the broker's quote clock. This bounds "obviously not a real
# millisecond epoch" so a zero, negative, or wildly out-of-range value is
# rejected as invalid rather than silently converted.
MIN_PLAUSIBLE_TICK_MSC = 946_684_800_000      # 2000-01-01T00:00:00Z
MAX_PLAUSIBLE_TICK_MSC = 4_102_444_800_000     # 2100-01-01T00:00:00Z


@dataclass(frozen=True)
class FreshnessPolicy:
    """Caller-supplied freshness thresholds. No pilot default is assumed.

    max_age_seconds: a quote older than this (by source time) is stale and
        cannot authorize a fresh-quote scan.
    future_tolerance_seconds: a source time ahead of the evaluation time by
        more than this is treated as an invalid (future-dated) timestamp.
    source_offset_seconds: added to the source timestamp to convert it to UTC
        before measuring age. The confirmed broker offset must be passed in;
        it is not guessed here.
    """

    max_age_seconds: float
    future_tolerance_seconds: float
    source_offset_seconds: int = 0

    def __post_init__(self):
        for name in ('max_age_seconds', 'future_tolerance_seconds'):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f'{name} must be a finite, non-negative number')
        if type(self.source_offset_seconds) is not int:
            raise ValueError('source_offset_seconds must be an integer number of seconds')


def evaluate_quote_freshness(
    *,
    tick_time_msc,
    evaluated_utc_s,
    policy,
    symbol=None,
    mode='captured',
):
    """Return an FQ-01 freshness result for one quote.

    tick_time_msc: the raw MT5 source event timestamp in milliseconds. ``None``
        or a non-integer value represents a missing timestamp.
    evaluated_utc_s: the evaluation time in UTC seconds (wall clock for live,
        the configured cutoff for replay).
    policy: a FreshnessPolicy with the caller's thresholds.
    symbol: the affected series, recorded on the result.
    mode: 'synthetic', 'replay', 'captured', or 'live' for the evidence record.

    The result always carries ``fresh`` (bool), ``authorizes_scan`` (bool),
    ``check`` (the failed check name or 'fresh'), and the evidence fields the
    contract asks for. A failed freshness check never authorizes a scan.
    """

    def result(check, *, fresh, source_utc_s=None, age_seconds=None, detail=None):
        return {
            'check': check,
            'fresh': fresh,
            'authorizes_scan': fresh,
            'mode': mode,
            'symbol': symbol,
            'evaluated_utc_s': evaluated_utc_s,
            'source_utc_s': source_utc_s,
            'age_seconds': age_seconds,
            'max_age_seconds': policy.max_age_seconds,
            'future_tolerance_seconds': policy.future_tolerance_seconds,
            'source_offset_seconds': policy.source_offset_seconds,
            'detail': detail,
        }

    # Missing timestamp: cannot measure age from the source event.
    if tick_time_msc is None or isinstance(tick_time_msc, bool):
        return result('missing_source_timestamp', fresh=False,
                      detail='No source event timestamp on the quote.')
    try:
        tick_time_msc = int(tick_time_msc)
    except (TypeError, ValueError):
        return result('invalid_source_timestamp', fresh=False,
                      detail=f'Source timestamp is not an integer: {tick_time_msc!r}.')

    # Invalid timestamp: not a plausible millisecond epoch.
    if not MIN_PLAUSIBLE_TICK_MSC <= tick_time_msc <= MAX_PLAUSIBLE_TICK_MSC:
        return result('invalid_source_timestamp', fresh=False, detail=(
            f'Source timestamp {tick_time_msc} is outside the plausible epoch range.'))

    source_utc_s = tick_time_msc / 1000 + policy.source_offset_seconds
    age_seconds = evaluated_utc_s - source_utc_s

    # Future-dated beyond tolerance: an unusable clock disagreement.
    if age_seconds < -policy.future_tolerance_seconds:
        return result('future_source_timestamp', fresh=False,
                      source_utc_s=source_utc_s, age_seconds=age_seconds, detail=(
                          'Source time is ahead of evaluation time by '
                          f'{-age_seconds:.3f}s, beyond the '
                          f'{policy.future_tolerance_seconds:.3f}s tolerance.'))

    # Stale: older than the agreed limit. An old quote cannot authorize a scan.
    if age_seconds > policy.max_age_seconds:
        return result('stale', fresh=False, source_utc_s=source_utc_s,
                      age_seconds=age_seconds, detail=(
                          f'Quote age {age_seconds:.3f}s exceeds the '
                          f'{policy.max_age_seconds:.3f}s freshness limit.'))

    # Fresh: within tolerance and within the age limit.
    return result('fresh', fresh=True, source_utc_s=source_utc_s, age_seconds=age_seconds)
