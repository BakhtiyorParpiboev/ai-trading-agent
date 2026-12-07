import uuid

from django.db import models
from django.utils import timezone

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
