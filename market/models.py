import uuid

from django.db import models
from django.utils import timezone


class Instrument(models.Model):
    """Trading watchlist, independent of price history and scanner eligibility."""

    symbol = models.CharField(max_length=16, primary_key=True)

    def __str__(self):
        return self.symbol


class Candle(models.Model):
    class Timeframe(models.TextChoices):
        M15 = '15M', '15 minutes'
        H1 = '1H', '1 hour'
        H4 = '4H', '4 hours'
        D1 = '1D', '1 day'

    instrument = models.CharField(max_length=16)
    timeframe = models.CharField(max_length=3, choices=Timeframe.choices)
    opened_at = models.DateTimeField()
    open = models.DecimalField(max_digits=18, decimal_places=8)
    high = models.DecimalField(max_digits=18, decimal_places=8)
    low = models.DecimalField(max_digits=18, decimal_places=8)
    close = models.DecimalField(max_digits=18, decimal_places=8)

    class Meta:
        ordering = ['opened_at']
        constraints = [
            models.UniqueConstraint(
                fields=['instrument', 'timeframe', 'opened_at'],
                name='unique_candle_instrument_timeframe_open',
            ),
        ]


class BackfillCheckpoint(models.Model):
    """Resume point for candle backfills.

    Stores the opened_at of the last completed candle ingested for an
    (instrument, timeframe) series. A later backfill skips any input row whose
    opened_at is at or before this value, so an interrupted run can resume
    without reprocessing rows it already stored.
    """

    instrument = models.CharField(max_length=16)
    timeframe = models.CharField(max_length=3, choices=Candle.Timeframe.choices)
    last_opened_at = models.DateTimeField()
    candles_ingested = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['instrument', 'timeframe']
        constraints = [
            models.UniqueConstraint(
                fields=['instrument', 'timeframe'],
                name='unique_backfill_checkpoint_instrument_timeframe',
            ),
        ]

    def __str__(self):
        return f'{self.instrument} {self.timeframe} @ {self.last_opened_at.isoformat()}'


class Proposal(models.Model):
    class Direction(models.TextChoices):
        LONG = 'LONG', 'Long'
        SHORT = 'SHORT', 'Short'

    class Confirmation(models.TextChoices):
        UNCONFIRMED = 'UNCONFIRMED', 'Unconfirmed'
        PENDING = 'PENDING', 'Pending confirmation'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        FAILED = 'FAILED', 'Failed'
        EXPIRED = 'EXPIRED', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instrument = models.CharField(max_length=16)
    setup_timeframe = models.CharField(max_length=3, choices=Candle.Timeframe.choices)
    trigger_timeframe = models.CharField(max_length=3, choices=Candle.Timeframe.choices)
    direction = models.CharField(max_length=5, choices=Direction.choices)
    proposed_at = models.DateTimeField(default=timezone.now)
    rule_version = models.CharField(max_length=64)
    confirmation_status = models.CharField(
        max_length=11, choices=Confirmation.choices, default=Confirmation.UNCONFIRMED
    )
    evidence = models.JSONField(default=dict, blank=True)
    expected_path = models.TextField(blank=True)
    alternative_path = models.TextField(blank=True)
    entry_price = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    stop_loss = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    take_profit_1 = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    take_profit_2 = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    risk = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['proposed_at', 'id']


class Decision(models.Model):
    class Action(models.TextChoices):
        TAKE = 'TAKE', 'Take'
        PASS = 'PASS', 'Pass'
        WAIT = 'WAIT', 'Wait'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    proposal = models.ForeignKey(Proposal, on_delete=models.PROTECT, related_name='decisions')
    action = models.CharField(max_length=4, choices=Action.choices)
    decided_at = models.DateTimeField(default=timezone.now)
    reason = models.TextField()
    # Evidence available at this review, including any eligibility or level revisions.
    evidence = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['decided_at', 'id']


class Fill(models.Model):
    class Leg(models.TextChoices):
        ENTRY = 'ENTRY', 'Entry'
        EXIT = 'EXIT', 'Exit'

    class Source(models.TextChoices):
        MANUAL = 'MANUAL', 'Manually recorded'
        DEMO = 'DEMO', 'Synthetic demo'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    decision = models.ForeignKey(Decision, on_delete=models.PROTECT, related_name='fills')
    leg = models.CharField(max_length=5, choices=Leg.choices)
    source = models.CharField(max_length=6, choices=Source.choices, default=Source.MANUAL)
    filled_at = models.DateTimeField()
    price = models.DecimalField(max_digits=18, decimal_places=8)
    quantity = models.DecimalField(max_digits=20, decimal_places=8)
    execution_cost = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True)
    cost_currency = models.CharField(max_length=3, blank=True)
    realized_r = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['filled_at', 'id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gt=0, quantity__gt=0),
                name='fill_positive_price_and_quantity',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(execution_cost__isnull=True, cost_currency='')
                    | (models.Q(execution_cost__isnull=False) & ~models.Q(cost_currency=''))
                ),
                name='fill_cost_and_currency_together',
            ),
        ]


class ReplaySetup(models.Model):
    """One sequential replay stream per instrument, setup and experiment."""
    id = models.UUIDField(primary_key=True, editable=False)
    active_range = models.CharField(max_length=64, unique=True, null=True)
    frozen = models.JSONField()
    state = models.CharField(max_length=16, default='ARMED')
    last_ms = models.BigIntegerField()
    attempts = models.PositiveIntegerField(default=0)
    inside = models.PositiveIntegerField(default=0)
    proposal = models.ForeignKey(Proposal, null=True, on_delete=models.PROTECT)
    last_result = models.JSONField(default=dict)


class PositionMonitor(models.Model):
    """Frozen exit levels and the persisted monitoring handoff for a manual entry."""

    decision = models.OneToOneField(Decision, primary_key=True, on_delete=models.PROTECT)
    levels = models.JSONField()
    touches = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default="TRACKING")
    last_healthy_ms = models.BigIntegerField(null=True)
    last_check_ms = models.BigIntegerField(null=True)
    handoff_ms = models.BigIntegerField(null=True)
    handoff_reason = models.CharField(max_length=80, blank=True)


class SetupNotification(models.Model):
    """One persisted inbox message per stage of a setup review."""

    class Stage(models.TextChoices):
        INITIAL = "INITIAL", "Initial"
        REMINDER = "REMINDER", "Reminder"
        FINAL = "FINAL", "Final"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PUBLISHED = "PUBLISHED", "Published to inbox"
        CANCELLED = "CANCELLED", "Cancelled"

    proposal = models.ForeignKey(Proposal, on_delete=models.PROTECT, related_name="setup_notifications")
    stage = models.CharField(max_length=8, choices=Stage.choices)
    due_at = models.DateTimeField()
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    published_at = models.DateTimeField(null=True)
    cancellation_reason = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["due_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["proposal", "stage"], name="unique_setup_notice_stage"),
        ]
        indexes = [
            models.Index(fields=["status", "due_at"], name="setup_notice_due_idx"),
        ]
