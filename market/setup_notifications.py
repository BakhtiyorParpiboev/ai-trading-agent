"""Persistent scheduling and local inbox publication for setup review."""

from datetime import datetime

from django.db import transaction
from django.utils import timezone

from market.data_validation import utc_label, utc_ms
from market.models import Decision, Proposal, SetupNotification
from market.setup_review import deadline_for, decisions_before_close, review_lifecycle, signal_deadline

Stage = SetupNotification.Stage
Status = SetupNotification.Status
Confirmation = Proposal.Confirmation


@transaction.atomic
def schedule(proposal, calendar, timeframe):
    if proposal.confirmation_status != Confirmation.PENDING:
        return None
    if proposal.setup_notifications.exists():
        return proposal.setup_notifications.get(stage=Stage.FINAL).due_at
    signal_ms = utc_ms(proposal.proposed_at.isoformat())
    deadline = deadline_for(proposal) or signal_deadline(calendar, timeframe, signal_ms)
    if deadline is None:
        return None
    expiry = utc_ms(deadline.isoformat())
    SetupNotification.objects.bulk_create([
        SetupNotification(proposal=proposal, stage=stage, due_at=datetime.fromisoformat(utc_label(ms)))
        for stage, ms in (
            (Stage.INITIAL, signal_ms),
            (Stage.REMINDER, signal_ms + (expiry - signal_ms) // 2),
            (Stage.FINAL, expiry),
        )
    ], ignore_conflicts=True)
    return proposal.setup_notifications.get(stage=Stage.FINAL).due_at


def _record(row):
    proposal = row.proposal
    return dict(notification_id=f"{row.proposal_id}:{row.stage}", candidate_id=str(row.proposal_id),
                instrument=proposal.instrument, direction=proposal.direction,
                trigger_timeframe=proposal.trigger_timeframe, stage=row.stage,
                due_utc=row.due_at.isoformat(), signal_utc=proposal.proposed_at.isoformat(),
                published_utc=row.published_at.isoformat() if row.published_at else None,
                status=row.status, cancellation_reason=row.cancellation_reason or None,
                setup_percent=proposal.evidence.get("setup_quality", {}).get("percent"),
                message={
                    Stage.INITIAL: "Setup ready for human review.",
                    Stage.REMINDER: "Setup still awaiting review.",
                    Stage.FINAL: "Setup expired at the next candle close.",
                }[row.stage])


def inbox(proposal):
    return [_record(row) for row in proposal.setup_notifications.all()]


@transaction.atomic
def record_review(proposal_id, action, reason, *, now=None):
    """Record a human Reject or Wait for a scheduled setup review."""
    if action not in (Decision.Action.PASS, Decision.Action.WAIT) or not reason.strip():
        raise ValueError("Choose Reject or Wait and enter the reason.")
    proposal = Proposal.objects.select_for_update().get(pk=proposal_id)
    now = timezone.now() if now is None else now
    current = review_lifecycle(proposal, now=now)
    if current["state"] not in ("PENDING_REVIEW", "WAIT_FOR_NEXT_CLOSE"):
        raise ValueError("This setup is no longer open for a decision.")
    decision = Decision.objects.create(proposal=proposal, action=action, reason=reason.strip(), decided_at=now)
    pending = proposal.setup_notifications.filter(status=Status.PENDING)
    if action == Decision.Action.PASS:
        proposal.confirmation_status = Confirmation.FAILED
        proposal.save(update_fields=["confirmation_status"])
        pending.update(status=Status.CANCELLED, cancellation_reason="REJECTED")
    else:
        pending.exclude(stage=Stage.FINAL).update(status=Status.CANCELLED, cancellation_reason="WAIT_FOR_NEXT_CLOSE")
    return decision


@transaction.atomic
def publish_for_setup(proposal_id, *, now=None):
    proposal = Proposal.objects.select_for_update().get(pk=proposal_id)
    now = timezone.now() if now is None else now
    pending = proposal.setup_notifications.filter(status=Status.PENDING)
    expires = proposal.setup_notifications.get(stage=Stage.FINAL).due_at
    terminal, latest = decisions_before_close(proposal, now, expires)
    if terminal or proposal.confirmation_status != Confirmation.PENDING:
        rejected = proposal.confirmation_status == Confirmation.FAILED or (
            terminal and terminal.action == Decision.Action.PASS
        )
        if rejected and proposal.confirmation_status == Confirmation.PENDING:
            proposal.confirmation_status = Confirmation.FAILED
            proposal.save(update_fields=["confirmation_status"])
        pending.update(status=Status.CANCELLED, cancellation_reason="REJECTED" if rejected else "REVIEW_CLOSED")
        return []

    published = []
    for row in pending.filter(due_at__lte=now):
        if row.stage != Stage.FINAL and (now >= expires or (latest and latest.action == Decision.Action.WAIT)):
            row.status = Status.CANCELLED
            row.cancellation_reason = "EXPIRED" if now >= expires else "WAIT_FOR_NEXT_CLOSE"
            row.save(update_fields=["status", "cancellation_reason"])
            continue
        row.status = Status.PUBLISHED
        row.published_at = now
        row.save(update_fields=["status", "published_at"])
        if row.stage == Stage.FINAL:
            proposal.confirmation_status = Confirmation.EXPIRED
            proposal.save(update_fields=["confirmation_status"])
        published.append(_record(row))
    return published


def publish_due():
    due = SetupNotification.objects.filter(status=Status.PENDING, due_at__lte=timezone.now())
    for proposal_id in due.order_by("proposal_id").values_list("proposal_id", flat=True).distinct().iterator():
        yield from publish_for_setup(proposal_id)
