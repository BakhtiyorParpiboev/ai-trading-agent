"""Observe exit levels and hand off monitoring without recording synthetic fills."""

from datetime import datetime
from decimal import Decimal
from math import isfinite

from django.db import transaction

from market.data_validation import utc_label
from market.models import Decision, Fill, PositionMonitor
from scripts.quote_freshness import FreshnessPolicy, evaluate_quote_freshness


def monitor_view(state, now_ms, heartbeat_timeout_s):
    status, reason = state.status, state.handoff_reason
    if status == "TRACKING" and (
        state.last_healthy_ms is None or now_ms - state.last_healthy_ms >= heartbeat_timeout_s * 1000
    ):
        status, reason = "HUMAN", "MONITOR_HEARTBEAT_EXPIRED"
    return dict(decision_id=str(state.decision_id), status=status, handoff_reason=reason or None,
                handoff_utc=utc_label(state.handoff_ms), last_healthy_utc=utc_label(state.last_healthy_ms),
                last_check_utc=utc_label(state.last_check_ms), levels=state.levels, touches=state.touches)


def freeze_levels(proposal):
    values = dict(sl=proposal.stop_loss, tp1=proposal.take_profit_1, tp2=proposal.take_profit_2)
    if not proposal.entry_price or not values["sl"] or not values["tp1"]:
        raise ValueError("Approved entry, stop and first target prices are required.")
    sign = 1 if proposal.direction == "LONG" else -1
    entry = proposal.entry_price
    if not (values["sl"] * sign < entry * sign < values["tp1"] * sign):
        raise ValueError("Approved exit levels are on the wrong side of entry.")
    if values["tp2"] is not None and not values["tp1"] * sign < values["tp2"] * sign:
        raise ValueError("TP2 must be beyond TP1 in the trade direction.")
    return dict(direction=proposal.direction, **{key: str(val) if val is not None else None
                                               for key, val in values.items()})


def quote_error(quote, clock, max_quote_age_s):
    if (not clock.synchronized or clock.offset_ms is None or not isfinite(clock.offset_ms)
            or abs(clock.offset_ms) > 1000):
        return "CLOCK_UNAVAILABLE"
    if quote is None:
        return "QUOTES_UNAVAILABLE"
    if not (isfinite(quote.bid) and isfinite(quote.ask) and 0 < quote.bid <= quote.ask
            and type(quote.source_ms) is int):
        return "INVALID_QUOTE"
    assessment = evaluate_quote_freshness(
        tick_time_msc=quote.source_ms, evaluated_utc_s=clock.now_ms / 1000,
        policy=FreshnessPolicy(max_quote_age_s, 1),
    )
    if not assessment["fresh"] or quote.source_ms > clock.now_ms:
        return "STALE_QUOTE" if assessment["check"] == "stale" else "INVALID_QUOTE_TIMESTAMP"
    return None


@transaction.atomic
def observe(decision_id, clock, quote, *, feed, max_quote_age_s, heartbeat_timeout_s, resume=False):
    if min(max_quote_age_s, heartbeat_timeout_s) <= 0:
        raise ValueError("Monitoring age and heartbeat limits must be positive.")
    decision = Decision.objects.select_for_update().select_related("proposal").get(pk=decision_id)
    cutoff = datetime.fromisoformat(utc_label(clock.now_ms))
    if decision.action != Decision.Action.TAKE or decision.decided_at > cutoff:
        raise ValueError("Monitoring needs a recorded TAKE decision at the evaluation time.")
    fills = list(decision.fills.filter(filled_at__lte=cutoff))
    entered = sum(fill.quantity for fill in fills if fill.leg == Fill.Leg.ENTRY)
    exited = sum(fill.quantity for fill in fills if fill.leg == Fill.Leg.EXIT)
    if entered <= 0 or exited > entered:
        raise ValueError("Monitoring needs a valid manual fill history.")
    source = decision.proposal.evidence.get("source", {}).get("feed")
    if source and source != feed:
        raise ValueError("Monitoring feed does not match the proposal's evidence.")
    state = PositionMonitor.objects.filter(decision=decision).first()
    created = state is None
    if created:
        state = PositionMonitor(decision=decision, levels=dict(freeze_levels(decision.proposal), feed=feed))
    if state.levels["feed"] != feed:
        raise ValueError("Monitoring feed does not match the frozen position.")
    if state.last_check_ms is not None and clock.now_ms < state.last_check_ms:
        raise ValueError("Monitoring time cannot move backwards.")
    previous = monitor_view(state, clock.now_ms, heartbeat_timeout_s)
    state.last_check_ms = clock.now_ms
    remaining = entered - exited
    if remaining == 0:
        state.status = "CLOSED"
        state.handoff_reason = ""
    else:
        error = quote_error(quote, clock, max_quote_age_s)
        if error or (not created and previous["status"] == "HUMAN" and not resume):
            if state.status != "HUMAN":
                state.handoff_ms = clock.now_ms
            state.status = "HUMAN"
            state.handoff_reason = error or previous["handoff_reason"]
        else:
            state.status = "TRACKING"
            state.handoff_reason = ""
            state.last_healthy_ms = clock.now_ms
            sign = 1 if state.levels["direction"] == "LONG" else -1
            price = Decimal(str(quote.bid if sign == 1 else quote.ask))
            after_entry = any(fill.leg == Fill.Leg.ENTRY and fill.filled_at <= datetime.fromisoformat(
                utc_label(quote.source_ms)) for fill in fills)
            if after_entry:
                for level in ("sl", "tp1", "tp2"):
                    value = state.levels[level]
                    if value is None:
                        continue
                    delta = sign * (price - Decimal(value))
                    if (level == "sl" and delta <= 0) or (level != "sl" and delta >= 0):
                        state.touches.setdefault(level, dict(quote_utc=utc_label(quote.source_ms),
                                                             price=str(price)))
    state.save()
    return dict(monitor_view(state, clock.now_ms, heartbeat_timeout_s), entered=str(entered),
                exited=str(exited), remaining=str(remaining), fills=[
                    dict(id=str(fill.pk), leg=fill.leg, quantity=str(fill.quantity), price=str(fill.price),
                         filled_at=fill.filled_at.isoformat())
                    for fill in fills
                ])
