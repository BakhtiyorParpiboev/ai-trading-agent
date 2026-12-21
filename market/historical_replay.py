"""Point-in-time H1 replay using the same discovery and signal path as auto_h1."""
from collections import defaultdict

from django.db import transaction

from market.auto_h1 import discover
from market.data_validation import (
    Calendar, Candle, ClockReading, DURATION_MS, Quote, Session, Thresholds, utc_label,
)
from market.instruments import INSTRUMENTS
from market.live_scanner import LOOKBACKS, RULE_VERSION
from market.models import ReplaySetup, Proposal
from market.news_gate import assess_news
from market.replay import digest
from market.setup_rules import ZONES


def observations(fixture):
    """Sort by receipt, never by the position of a row in the fixture."""
    events = []
    for tf in LOOKBACKS:
        for row in fixture["candles"][tf]:
            bar = Candle(**row)
            if not 0 < bar.open_ms <= bar.requested_ms <= bar.received_ms:
                raise ValueError("Invalid candle timestamps.")
            events.append((bar.received_ms, tf, bar.open_ms, digest(row), bar))
    for item in fixture["quotes"]:
        row = dict(item)
        received = row.pop("received_ms")
        quote = Quote(**row)
        if not 0 < quote.source_ms <= received:
            raise ValueError("Invalid quote timestamps.")
        events.append((received, "quote", quote.source_ms, digest(item), quote))
    return iter(sorted(events, key=lambda event: event[:4]))


@transaction.atomic
def replay_history(fixture):
    symbol, session = fixture["symbol"], fixture["session"]
    if symbol not in INSTRUMENTS or session not in ZONES:
        raise ValueError("Unknown instrument or session.")
    config = dict(fixture["calendar"])
    config["sessions"] = tuple(Session(**s) for s in config["sessions"])
    calendar = Calendar(**config)
    start, end = fixture["start_ms"], fixture["end_ms"]
    if not calendar.verified_from_ms <= start <= end <= calendar.verified_until_ms:
        raise ValueError("Replay window outside calendar coverage.")
    limits = {tf: Thresholds(**fixture["context_limits"][tf]) for tf in ("H4", "D1")}
    feed = "historical-h1/" + fixture["feed"]
    if (ReplaySetup.objects.filter(frozen__source__feed=feed).exists()
            or Proposal.objects.filter(evidence__source__feed=feed).exists()):
        raise ValueError("Replay namespace already in use.")

    count = (end - start) // DURATION_MS["H1"] + 2
    closes = [slot.close_ms for slot in calendar.closed_slots("H1", end, count)
              if slot.close_ms >= start]
    if not closes:
        raise ValueError("No H1 close in replay window.")
    events = observations(fixture)
    event = next(events, None)
    history = {tf: defaultdict(list) for tf in LOOKBACKS}
    quote = None
    timeline, candidates = [], {}
    for cutoff in closes:
        while event and event[0] <= cutoff:
            received, tf, stamp, _, value = event
            if tf == "quote":
                if quote is None or stamp >= quote.source_ms:
                    quote, quote_received = value, received
            else:
                history[tf][stamp].append(value)
            event = next(events, None)
        candles = {}
        for tf, size in LOOKBACKS.items():
            slots = calendar.closed_slots(tf, cutoff, size)
            candles[tf] = [bar for slot in slots for bar in history[tf].get(slot.open_ms, ())
                           if slot.close_ms <= bar.requested_ms]
        state = discover(symbol=symbol, feed=feed, session=session, calendar=calendar,
                         clock=ClockReading(cutoff, True, 0), connected=True,
                         quote=quote, candles=candles, context_limits=limits,
                         news=assess_news(None, symbol, cutoff, 1))
        timeline.append(dict(at=utc_label(cutoff), **state))
        for row in state.get("results", []):
            key = row.get("candidate_id")
            if not key or key in candidates:
                continue
            proposal = Proposal.objects.get(pk=key)
            evidence = proposal.evidence
            latest = {tf: max(c["received_ms"] for c in series["candles"])
                      for tf, series in evidence["series"].items()}
            if (row["signal_utc"] != utc_label(cutoff) or evidence["freeze_ms"] >= cutoff
                    or max(*latest.values(), quote_received) > cutoff):
                raise ValueError("Candidate evidence exceeds decision cutoff.")
            candidates[key] = dict(id=key, direction=proposal.direction, at=utc_label(cutoff),
                                   frozen_at=utc_label(evidence["freeze_ms"]),
                                   last_received_ms=latest, quote_received_ms=quote_received,
                                   evidence_digest=digest(evidence))
    # No production proposals, review notices or armed lines survive this run.
    transaction.set_rollback(True)
    return dict(rule=RULE_VERSION, symbol=symbol, timeline=timeline, candidates=list(candidates.values()))
