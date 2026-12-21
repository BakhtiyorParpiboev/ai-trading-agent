"""Spotware demo M15 range discovery and closed-bar breakout review."""
from dataclasses import asdict

from django.db import transaction

from market.bias import MarketBiasV2
from market.data_validation import DEFAULTS, MarketDataValidator, Status, utc_label
from market.instruments import INSTRUMENTS
from market.models import Proposal, ReplaySetup
from market.replay import advance, digest
from market.setup_notifications import schedule
from market.setup_rules import LIMITS, ZONES, range_zone

VERSION = "v2-m15-range/demo-1"
LOOKBACKS = {"M5": 1, "M15": 100, "H4": 100, "D1": 100}


@transaction.atomic
def discover(*, symbol, feed, session, calendar, clock, candles, quote, connected, news, context_limits):
    if symbol not in INSTRUMENTS or session not in ZONES or not feed.startswith("cTrader/demo/"):
        raise ValueError("Invalid M15 demo configuration.")
    base = dict(symbol=symbol, entry_authorized=False)
    if not connected:
        return dict(base, status="FEED_UNAVAILABLE")
    validator = MarketDataValidator({symbol: calendar}, thresholds=dict(DEFAULTS, **context_limits))
    rows, raw, context = {}, {}, dict(news=news)
    for tf, count in LOOKBACKS.items():
        optional = tf in ("H4", "D1")
        check = validator.validate(symbol, tf, clock=clock, candles=candles.get(tf, ()),
                                   quote=quote, lookback=count, context_only=optional)
        if check.status not in (Status.VALID, Status.STALE_QUOTE):
            if optional:
                context[tf] = "INCOMPLETE/" + check.status.value
                continue
            return dict(base, status="DATA_BLOCKED", timeframe=tf, reason=check.status.value)
        slots = calendar.closed_slots(tf, clock.now_ms, count)
        if optional:
            if slots[-1].close_ms > raw["M15"]["closes"][-1]:
                return dict(base, status="DATA_BLOCKED", timeframe=tf, reason="FUTURE_CONTEXT")
            context[tf] = MarketBiasV2().classify(check.candles)["bias_v2"]
        rows[tf] = check.candles
        raw[tf] = dict(status=check.status.value, candles=[asdict(c) for c in check.candles],
                       closes=[slot.close_ms for slot in slots])
    context["stale_quote"] = any(item["status"] == Status.STALE_QUOTE for item in raw.values())
    closes = raw["M15"]["closes"]
    signal = closes[-1]
    base["close"] = utc_label(signal)
    source = dict(feed=feed, symbol=symbol, version=VERSION)
    active = digest([source, "M15"])
    run = ReplaySetup.objects.select_for_update().filter(active_range=active).first()
    if run:
        if run.last_ms >= signal:
            return dict(base, status="WAIT_NEXT_CLOSE")
        if run.last_ms != closes[-2]:
            run.state, run.active_range = "INVALID", None
            run.save(update_fields=["state", "active_range"])
            return dict(base, status="MISSED_CLOSE")
        spec = run.frozen["spec"]
        action = "scan"
    else:
        bars = rows["M15"]
        minimum, maximum = LIMITS["M15"]
        for length in range(minimum, maximum + 1):
            start = len(bars) - length
            try:
                range_zone(bars, start, "M15")
            except ValueError:
                continue
            spec = dict(tf="M15", kind="range", session=session, start_ms=bars[start].open_ms)
            break
        else:
            return dict(base, status="SEARCHING")
        action = "freeze"
    result = advance(source=source, spec=spec, rows=rows, raw=raw, context=context,
                     signal=signal, calendar=calendar, clock=clock, quote=quote,
                     spreads=(), action=action, split="demo")
    if result.get("attempt_id") and result["setup_quality"]["review_required"]:
        proposal = Proposal.objects.get(pk=result["attempt_id"])
        schedule(proposal, calendar, "M15")
        base.update(candidate_id=str(proposal.pk), direction=proposal.direction)
    return dict(base, status=result["status"], setup_id=result["setup_id"])
