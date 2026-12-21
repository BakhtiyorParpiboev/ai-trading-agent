"""Shared review lifetime for live candidates and development replay."""

from datetime import datetime

from django.utils import timezone

from market.data_validation import DURATION_MS, utc_label
from market.models import Decision, Fill, Proposal


def next_close(calendar, timeframe, signal_ms):
    """Find the next completed bucket on the verified broker grid."""
    period = DURATION_MS[timeframe]
    offset = calendar.alignment_seconds[timeframe] * 1000
    for session in calendar.sessions:
        anchor = max(signal_ms, session.open_ms)
        if anchor >= session.close_ms:
            continue
        boundary = min((anchor - offset) // period * period + offset + period, session.close_ms)
        slots = calendar.closed_slots(timeframe, boundary, 1)
        if slots and signal_ms < slots[-1].close_ms == boundary:
            return boundary
    return None


def signal_deadline(calendar, timeframe, signal_ms):
    boundary = next_close(calendar, timeframe, signal_ms)
    return datetime.fromisoformat(utc_label(boundary)) if boundary is not None else None


def deadline_for(proposal):
    recorded = proposal.evidence.get("review_deadline_utc")
    if recorded:
        return datetime.fromisoformat(recorded)
    return proposal.setup_notifications.filter(stage="FINAL").values_list("due_at", flat=True).first()


def decisions_before_close(proposal, now, deadline):
    visible = proposal.decisions.filter(decided_at__gte=proposal.proposed_at, decided_at__lte=now,
                                        decided_at__lt=deadline)
    first = visible.first()
    if first is None:
        return None, None
    if first.action == Decision.Action.WAIT:
        rejected = visible.filter(action=Decision.Action.PASS).first()
        return rejected, rejected or visible.filter(action=Decision.Action.WAIT).last()
    return first, first


def review_lifecycle(proposal, *, now=None, deadline=None):
    now = timezone.now() if now is None else now
    deadline = deadline if deadline is not None else deadline_for(proposal)
    confirmation = Proposal.Confirmation
    state, latest = "NOT_QUEUED", None
    if proposal.confirmation_status != confirmation.UNCONFIRMED:
        if now < proposal.proposed_at:
            state = "NOT_STARTED"
        elif deadline is None:
            state = "DEADLINE_UNVERIFIED"
        else:
            terminal, latest = decisions_before_close(proposal, now, deadline)
            if proposal.confirmation_status == confirmation.FAILED or (
                terminal and terminal.action == Decision.Action.PASS
            ):
                state = "DISQUALIFIED"
            elif proposal.confirmation_status == confirmation.EXPIRED or now >= deadline:
                state = "EXPIRED"
            elif proposal.decisions.filter(fills__leg=Fill.Leg.ENTRY, fills__filled_at__lte=now).exists():
                state = "ENTRY_RECORDED"
            elif terminal and terminal.action == Decision.Action.TAKE:
                state = "CONFIRMED"
            elif latest and latest.action == Decision.Action.WAIT:
                state = "WAIT_FOR_NEXT_CLOSE"
            else:
                state = "PENDING_REVIEW"
    return dict(state=state, expires_utc=deadline.isoformat() if deadline else None,
                before_expiry=deadline is not None and proposal.proposed_at <= now < deadline,
                entry_review_passed=state == "CONFIRMED",
                latest_action=latest.action if latest else None)
