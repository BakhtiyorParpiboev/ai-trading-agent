"""Ingest and backfill completed OHLC candles from a CSV pack.

The CSV contract follows the offline replay procedure in
docs/research/mvp-feed-evaluation.md: a header `time,open,high,low,close`
where `time` is the bar open. Rows are normalized to UTC, only completed
candles are kept, duplicates and out-of-order rows are rejected, and a
per-(instrument, timeframe) checkpoint lets an interrupted run resume.

The parse/normalize/filter helpers are module-level and DB-free so they can be
unit tested without a database. The command wires them to the Candle and
BackfillCheckpoint models.
"""
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone as dj_timezone

from market.models import BackfillCheckpoint, Candle

# Nominal duration of each timeframe, used to compute a candle's close from its
# open so incomplete (still-forming) candles can be excluded.
TIMEFRAME_DURATIONS = {
    '15M': timedelta(minutes=15),
    '1H': timedelta(hours=1),
    '4H': timedelta(hours=4),
    '1D': timedelta(days=1),
}

CSV_FIELDS = ('time', 'open', 'high', 'low', 'close')


@dataclass(frozen=True)
class ParsedCandle:
    """A single normalized candle with a timezone-aware UTC open."""

    opened_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def closes_at(self, timeframe):
        return self.opened_at + TIMEFRAME_DURATIONS[timeframe]


def normalize_timestamp(raw_time, source_offset_minutes=0):
    """Return a timezone-aware UTC datetime for a bar open.

    `raw_time` is an integer number of seconds. When `source_offset_minutes`
    is zero the value is treated as an absolute UTC Unix timestamp (the CSV
    contract). A non-zero offset treats the value as seconds on a fixed-offset
    wall clock (for example HistData's year-round UTC-05:00) and converts the
    instant to UTC by subtracting the offset.
    """
    try:
        seconds = int(raw_time)
    except (TypeError, ValueError) as error:
        raise ValueError(f'non-integer timestamp {raw_time!r}') from error
    instant = seconds - source_offset_minutes * 60
    return datetime.fromtimestamp(instant, tz=timezone.utc)


def _parse_decimal(raw_value, field):
    try:
        value = Decimal(str(raw_value).strip())
    except (InvalidOperation, AttributeError, ValueError) as error:
        raise ValueError(f'invalid {field} value {raw_value!r}') from error
    if not value.is_finite():
        raise ValueError(f'non-finite {field} value {raw_value!r}')
    return value


def parse_rows(rows, source_offset_minutes=0):
    """Parse raw CSV dict rows into ParsedCandle objects.

    Validates the OHLC relationship (high is the max, low is the min) and
    normalizes each open to UTC. Raises ValueError on any malformed row.
    """
    parsed = []
    for number, row in enumerate(rows, start=1):
        missing = [field for field in CSV_FIELDS if field not in row or row[field] in (None, '')]
        if missing:
            raise ValueError(f'row {number}: missing fields {", ".join(missing)}')
        opened_at = normalize_timestamp(row['time'], source_offset_minutes)
        values = {field: _parse_decimal(row[field], field) for field in ('open', 'high', 'low', 'close')}
        high, low = values['high'], values['low']
        if high < max(values['open'], values['close']) or low > min(values['open'], values['close']) or high < low:
            raise ValueError(f'row {number}: inconsistent OHLC {values}')
        parsed.append(ParsedCandle(opened_at=opened_at, **values))
    return parsed


def reject_duplicates_and_disorder(candles):
    """Return candles verified to be strictly increasing by opened_at.

    Rejects duplicate or out-of-order opens, matching the replay procedure's
    requirement to refuse duplicate and out-of-order candles within an input.
    """
    previous = None
    for index, candle in enumerate(candles, start=1):
        if previous is not None and candle.opened_at <= previous:
            raise ValueError(
                f'row {index}: opened_at {candle.opened_at.isoformat()} is not after '
                f'previous {previous.isoformat()} (duplicate or out of order)'
            )
        previous = candle.opened_at
    return candles


def filter_completed(candles, timeframe, as_of):
    """Keep only candles whose nominal close is at or before `as_of`.

    A candle is completed when opened_at + timeframe duration <= as_of, so a
    still-forming candle is excluded from storage.
    """
    return [candle for candle in candles if candle.closes_at(timeframe) <= as_of]


def after_checkpoint(candles, last_opened_at):
    """Drop candles at or before a stored checkpoint open for resume."""
    if last_opened_at is None:
        return list(candles)
    return [candle for candle in candles if candle.opened_at > last_opened_at]


class Command(BaseCommand):
    help = 'Backfill completed OHLC candles from a CSV, with UTC normalization, dedup, and checkpoint resume.'
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument('csv_path', help='Path to a CSV with header time,open,high,low,close')
        parser.add_argument('--instrument', default='EUR/USD')
        parser.add_argument('--timeframe', choices=sorted(TIMEFRAME_DURATIONS), required=True)
        parser.add_argument('--source-offset-minutes', type=int, default=0,
                            help='Fixed offset of the source wall clock from UTC, in minutes '
                                 '(e.g. -300 for a UTC-05:00 feed). Default 0 treats time as UTC Unix seconds.')
        parser.add_argument('--as-of', default=None,
                            help='ISO 8601 cutoff for completed candles. Defaults to now (UTC).')
        parser.add_argument('--reset-checkpoint', action='store_true',
                            help='Ignore and overwrite any existing checkpoint for this series.')

    def _resolve_as_of(self, raw):
        if raw is None:
            return dj_timezone.now()
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError as error:
            raise CommandError(f'invalid --as-of value {raw!r}: {error}') from error
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    def handle(self, *args, **options):
        timeframe = options['timeframe']
        instrument = options['instrument']
        as_of = self._resolve_as_of(options['as_of'])

        try:
            with open(options['csv_path'], newline='') as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None or [name.strip() for name in reader.fieldnames] != list(CSV_FIELDS):
                    raise CommandError(
                        f'CSV header must be {",".join(CSV_FIELDS)}; got {reader.fieldnames}'
                    )
                raw_rows = list(reader)
        except FileNotFoundError as error:
            raise CommandError(f'CSV not found: {options["csv_path"]}') from error

        try:
            parsed = parse_rows(raw_rows, options['source_offset_minutes'])
            reject_duplicates_and_disorder(parsed)
        except ValueError as error:
            raise CommandError(str(error)) from error

        completed = filter_completed(parsed, timeframe, as_of)
        skipped_incomplete = len(parsed) - len(completed)

        checkpoint = None
        if not options['reset_checkpoint']:
            checkpoint = BackfillCheckpoint.objects.filter(
                instrument=instrument, timeframe=timeframe
            ).first()
        last_opened_at = checkpoint.last_opened_at if checkpoint else None
        resumable = after_checkpoint(completed, last_opened_at)
        skipped_checkpoint = len(completed) - len(resumable)

        created = 0
        duplicates = 0
        with transaction.atomic():
            for candle in resumable:
                _, was_created = Candle.objects.get_or_create(
                    instrument=instrument,
                    timeframe=timeframe,
                    opened_at=candle.opened_at,
                    defaults={
                        'open': candle.open,
                        'high': candle.high,
                        'low': candle.low,
                        'close': candle.close,
                    },
                )
                created += int(was_created)
                duplicates += int(not was_created)

            if resumable:
                new_last = resumable[-1].opened_at
                total_before = checkpoint.candles_ingested if checkpoint else 0
                BackfillCheckpoint.objects.update_or_create(
                    instrument=instrument,
                    timeframe=timeframe,
                    defaults={
                        'last_opened_at': new_last,
                        'candles_ingested': total_before + created,
                    },
                )

        self.stdout.write(
            f'{instrument} {timeframe}: read {len(parsed)}, '
            f'skipped {skipped_incomplete} incomplete, '
            f'skipped {skipped_checkpoint} at/before checkpoint, '
            f'created {created}, {duplicates} already present.'
        )
