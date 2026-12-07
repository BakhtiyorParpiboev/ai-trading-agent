"""Tests for the backfill_candles ingest pipeline.

Pure parse/normalize/filter helpers are tested without a database. The command
path (dedup against the unique constraint and checkpoint resume) uses
django.test.TestCase so each test runs in its own transaction.
"""
import csv
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase as DjangoTestCase

from market.management.commands.backfill_candles import (
    ParsedCandle,
    after_checkpoint,
    filter_completed,
    normalize_timestamp,
    parse_rows,
    reject_duplicates_and_disorder,
)
from market.models import BackfillCheckpoint, Candle

# 2021-01-01T00:00:00Z as Unix seconds, a convenient aligned hourly open.
BASE_TS = 1609459200
HOUR = 3600


def _row(ts, o='1.10000', h='1.10100', l='1.09900', c='1.10050'):
    return {'time': str(ts), 'open': o, 'high': h, 'low': l, 'close': c}


class HelperTests(TestCase):
    def test_normalize_unix_seconds_are_utc(self):
        result = normalize_timestamp(BASE_TS)
        self.assertEqual(result, datetime(2021, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(result.tzinfo, timezone.utc)

    def test_normalize_subtracts_fixed_source_offset(self):
        # A wall-clock value on a UTC-05:00 feed is 5 hours earlier as an instant.
        result = normalize_timestamp(BASE_TS, source_offset_minutes=-300)
        self.assertEqual(result, datetime(2021, 1, 1, 5, tzinfo=timezone.utc))

    def test_normalize_rejects_non_integer(self):
        with self.assertRaises(ValueError):
            normalize_timestamp('not-a-number')

    def test_parse_rows_builds_decimal_candles(self):
        parsed = parse_rows([_row(BASE_TS)])
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].open, Decimal('1.10000'))
        self.assertEqual(parsed[0].opened_at, datetime(2021, 1, 1, tzinfo=timezone.utc))

    def test_parse_rows_rejects_inconsistent_ohlc(self):
        with self.assertRaises(ValueError):
            parse_rows([_row(BASE_TS, h='1.09000')])  # high below open/close

    def test_parse_rows_rejects_missing_field(self):
        bad = {'time': str(BASE_TS), 'open': '1.1', 'high': '1.2', 'low': '1.0'}
        with self.assertRaises(ValueError):
            parse_rows([bad])

    def test_reject_duplicates(self):
        candles = parse_rows([_row(BASE_TS), _row(BASE_TS)])
        with self.assertRaises(ValueError):
            reject_duplicates_and_disorder(candles)

    def test_reject_out_of_order(self):
        candles = parse_rows([_row(BASE_TS + HOUR), _row(BASE_TS)])
        with self.assertRaises(ValueError):
            reject_duplicates_and_disorder(candles)

    def test_filter_completed_excludes_still_forming(self):
        candles = parse_rows([_row(BASE_TS), _row(BASE_TS + HOUR)])
        # as_of is exactly the close of the first 1H candle, so only it is complete.
        as_of = datetime(2021, 1, 1, 1, tzinfo=timezone.utc)
        kept = filter_completed(candles, '1H', as_of)
        self.assertEqual([c.opened_at for c in kept], [datetime(2021, 1, 1, tzinfo=timezone.utc)])

    def test_after_checkpoint_drops_at_or_before(self):
        candles = parse_rows([_row(BASE_TS), _row(BASE_TS + HOUR), _row(BASE_TS + 2 * HOUR)])
        last = datetime(2021, 1, 1, tzinfo=timezone.utc)
        kept = after_checkpoint(candles, last)
        self.assertEqual([c.opened_at for c in kept],
                         [datetime(2021, 1, 1, 1, tzinfo=timezone.utc),
                          datetime(2021, 1, 1, 2, tzinfo=timezone.utc)])

    def test_after_checkpoint_none_keeps_all(self):
        candles = parse_rows([_row(BASE_TS)])
        self.assertEqual(len(after_checkpoint(candles, None)), 1)


def _write_csv(rows):
    handle = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, newline='')
    writer = csv.DictWriter(handle, fieldnames=['time', 'open', 'high', 'low', 'close'])
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    handle.close()
    return handle.name


class BackfillCommandTests(DjangoTestCase):
    instrument = 'EUR/USD'
    timeframe = '1H'
    # A cutoff far enough ahead that all fixture candles are complete.
    as_of = '2021-01-02T00:00:00+00:00'

    def _run(self, rows, **kwargs):
        path = _write_csv(rows)
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        call_command('backfill_candles', path, instrument=self.instrument,
                     timeframe=self.timeframe, as_of=self.as_of, **kwargs)

    def test_ingest_stores_completed_candles(self):
        self._run([_row(BASE_TS), _row(BASE_TS + HOUR), _row(BASE_TS + 2 * HOUR)])
        self.assertEqual(Candle.objects.count(), 3)
        checkpoint = BackfillCheckpoint.objects.get(instrument=self.instrument, timeframe=self.timeframe)
        self.assertEqual(checkpoint.last_opened_at, datetime(2021, 1, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(checkpoint.candles_ingested, 3)

    def test_incomplete_candle_excluded(self):
        # as_of lands inside the second candle, so only the first is complete.
        path = _write_csv([_row(BASE_TS), _row(BASE_TS + HOUR)])
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        call_command('backfill_candles', path, instrument=self.instrument,
                     timeframe=self.timeframe, as_of='2021-01-01T01:30:00+00:00')
        self.assertEqual(Candle.objects.count(), 1)
        self.assertEqual(Candle.objects.get().opened_at, datetime(2021, 1, 1, tzinfo=timezone.utc))

    def test_rerun_is_idempotent(self):
        rows = [_row(BASE_TS), _row(BASE_TS + HOUR)]
        self._run(rows)
        self._run(rows)
        self.assertEqual(Candle.objects.count(), 2)
        checkpoint = BackfillCheckpoint.objects.get(instrument=self.instrument, timeframe=self.timeframe)
        # Checkpoint resume means the second run stores nothing new.
        self.assertEqual(checkpoint.candles_ingested, 2)

    def test_checkpoint_resume_appends_new_rows(self):
        self._run([_row(BASE_TS), _row(BASE_TS + HOUR)])
        # Second pack overlaps the first two rows and adds a third.
        self._run([_row(BASE_TS), _row(BASE_TS + HOUR), _row(BASE_TS + 2 * HOUR)])
        self.assertEqual(Candle.objects.count(), 3)
        checkpoint = BackfillCheckpoint.objects.get(instrument=self.instrument, timeframe=self.timeframe)
        self.assertEqual(checkpoint.last_opened_at, datetime(2021, 1, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(checkpoint.candles_ingested, 3)

    def test_dedup_against_preexisting_candle(self):
        # A candle inserted outside the backfill is not duplicated by ingest.
        Candle.objects.create(instrument=self.instrument, timeframe=self.timeframe,
                              opened_at=datetime(2021, 1, 1, tzinfo=timezone.utc),
                              open=Decimal('1.1'), high=Decimal('1.2'),
                              low=Decimal('1.0'), close=Decimal('1.15'))
        self._run([_row(BASE_TS), _row(BASE_TS + HOUR)], reset_checkpoint=True)
        self.assertEqual(Candle.objects.count(), 2)

    def test_source_offset_normalizes_to_utc(self):
        self._run([_row(BASE_TS)], source_offset_minutes=-300)
        self.assertEqual(Candle.objects.get().opened_at, datetime(2021, 1, 1, 5, tzinfo=timezone.utc))

    def test_bad_header_raises(self):
        path = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, newline='')
        path.write('timestamp,o,h,l,c\n1,2,3,4,5\n')
        path.close()
        self.addCleanup(lambda: Path(path.name).unlink(missing_ok=True))
        with self.assertRaises(CommandError):
            call_command('backfill_candles', path.name, timeframe=self.timeframe)

    def test_duplicate_row_in_input_raises(self):
        path = _write_csv([_row(BASE_TS), _row(BASE_TS)])
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        with self.assertRaises(CommandError):
            call_command('backfill_candles', path, instrument=self.instrument,
                         timeframe=self.timeframe, as_of=self.as_of)
