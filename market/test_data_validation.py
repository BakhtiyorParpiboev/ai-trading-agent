from contextlib import closing
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from market.bias import MarketBiasV2
from market.data_validation import (
    DEFAULTS, Calendar, Candle, ClockReading, MarketDataValidator, Override, Quote,
    Session, Status, utc_ms,
)
from scripts.validate_ctrader_feed import ROOT, BiasDiagnostics, CTraderFeed, ScanLedger, Series, read_config

BASE = utc_ms('2026-11-30T10:00:00Z')
M = 60_000
PERIOD = 'M5'
EUR = Series('EURUSD', PERIOD)


def calendar():
    return Calendar(BASE - 2 * 24 * 60 * M, BASE + 24 * 60 * M,
                    (Session(BASE - 120 * M, BASE + 120 * M, 'regular'),),
                    {name: 0 for name in DEFAULTS})


def item(opened=BASE - 5 * M, requested=BASE, close=1.01, volume=10):
    return Candle(opened, 1.00, 1.02, .99, close, volume, requested, requested + 10)


class ValidatorTests(TestCase):
    def setUp(self):
        self.validator = MarketDataValidator({EUR.symbol: calendar()})

    def check(self, *, now=BASE + 1_000, candles=None, quote=True, clock=None, **kwargs):
        candles = (item(),) if candles is None else candles
        if quote is True:
            quote = Quote(now - 500, 1.01, 1.02)
        clock = clock or ClockReading(now, True, 10)
        return self.validator.validate(EUR.symbol, EUR.timeframe, clock=clock, candles=candles,
                                       quote=quote, **kwargs)

    def test_normal_input_and_candle_arrival_evidence(self):
        result = self.check()
        self.assertEqual(result.status, Status.VALID)
        self.assertEqual(result.expected.close_ms, BASE)
        self.assertEqual(result.actual_ms, BASE - 5 * M)
        self.assertEqual(result.arrival_delay_ms, 10)
        self.assertEqual(result.quote_age_s, .5)
        self.assertEqual(result.candles, (item(),))

    def test_grace_exact_boundary_missing_then_late_recovery(self):
        old = item(BASE - 10 * M)
        self.assertEqual(self.check(now=BASE + 10_000, candles=[old]).status, Status.WAITING_FOR_CANDLE)
        blocked = self.check(now=BASE + 10_001, candles=[old])
        self.assertEqual(blocked.status, Status.MISSING_CANDLE)
        self.assertEqual(blocked.actual_ms, old.open_ms)
        self.assertEqual(blocked.missing_opens, (BASE - 5 * M,))
        result = self.check(now=BASE + 11_000, candles=[old, item(requested=BASE + 10_500)])
        self.assertTrue(result.valid)
        self.assertEqual(result.arrival_delay_ms, 10_510)

    def test_forming_and_inflight_requests_cannot_supply_latest_closed(self):
        preview = item(requested=BASE - 5)
        forming = item(opened=BASE)
        self.assertEqual(self.check(candles=[preview, forming]).status, Status.WAITING_FOR_CANDLE)
        result = self.check(candles=[item(), forming])
        self.assertEqual(result.candles, (item(),))

    def test_quote_current_future_and_exact_age_boundaries(self):
        now = BASE + 1_000
        for delta, status in ((5000, Status.VALID), (5001, Status.STALE_QUOTE),
                              (-1000, Status.VALID), (-1001, Status.FUTURE_TIMESTAMP)):
            with self.subTest(delta=delta):
                result = self.check(now=now, quote=Quote(now - delta, 1, 1.01))
                self.assertEqual(result.status, status)

    def test_malformed_candle_and_quote_values(self):
        now = BASE + 1_000
        cases = [dict(quote=None), dict(quote=Quote(now, 1.02, 1.01)),
                 dict(quote=Quote(None, 1, 2)), dict(quote=Quote(now, 1, float('inf'))),
                 dict(candles=[item(volume=0)]), dict(candles=[item(close=1.03)])]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.check(**case).status, Status.INVALID_MARKET_DATA)

    def test_future_candle_and_collector_offset(self):
        now = BASE + 1_000
        self.assertEqual(self.check(candles=[item(opened=now + 1001)]).status, Status.FUTURE_TIMESTAMP)
        for offset, status in ((1000, Status.VALID), (1000.01, Status.CLOCK_SYNC_ERROR),
                               (-1000.01, Status.CLOCK_SYNC_ERROR), (None, Status.CLOCK_SYNC_ERROR)):
            with self.subTest(offset=offset):
                self.assertEqual(self.check(clock=ClockReading(now, True, offset)).status, status)
        failed = self.check(clock=ClockReading(now, False, 0))
        self.assertEqual(failed.status, Status.CLOCK_SYNC_ERROR)

    def test_historical_gap_and_duplicates(self):
        oldest = item(BASE - 15 * M)
        self.assertEqual(self.check(candles=[oldest, item()], lookback=3).status, Status.MISSING_CANDLE)
        middle = item(BASE - 10 * M)
        result = self.check(candles=[item(), oldest, middle, middle], lookback=3)
        self.assertEqual(result.candles, (oldest, middle, item()))
        self.assertEqual(result.duplicate_count, 1)
        conflicting = replace(middle, close=1.011)
        self.assertEqual(self.check(candles=[oldest, middle, conflicting, item()], lookback=3).status,
                         Status.INVALID_MARKET_DATA)
        off_grid = item(BASE - 11 * M)
        self.assertEqual(self.check(candles=[oldest, middle, off_grid, item()], lookback=3).status,
                         Status.INVALID_MARKET_DATA)

    def test_calendar_reopening_after_weekend_excludes_scheduled_gap(self):
        friday_end = BASE - 3 * 24 * 60 * M
        self.validator = MarketDataValidator({EUR.symbol: Calendar(
            friday_end - 120 * M, BASE + 60 * M,
            (Session(friday_end - 60 * M, friday_end, 'friday'),
             Session(BASE, BASE + 60 * M, 'monday')), {PERIOD: 0})})
        self.assertEqual(self.check(now=BASE - M).status, Status.MARKET_CLOSED)
        self.assertEqual(self.check(now=BASE + M).status, Status.WAITING_FOR_CANDLE)
        now = BASE + 5 * M + 1000
        result = self.check(now=now, candles=[item(friday_end - 5 * M), item(BASE, requested=BASE + 5 * M)],
                            lookback=2)
        self.assertTrue(result.valid)
        self.assertEqual(result.missing_opens, ())

    def test_shortened_session_and_same_bucket_break(self):
        split = Calendar(BASE - 60 * M, BASE + 60 * M,
                         (Session(BASE - 60 * M, BASE + M, 'first'),
                          Session(BASE + 2 * M, BASE + 4 * M, 'second'),
                          Session(BASE + 5 * M, BASE + 60 * M, 'third')), {PERIOD: 0})
        self.assertEqual(split.closed_slots(PERIOD, BASE + 2 * M + 1, 1)[-1].open_ms, BASE - 5 * M)
        shortened = split.closed_slots(PERIOD, BASE + 4 * M, 1)[-1]
        self.assertEqual((shortened.open_ms, shortened.close_ms), (BASE, BASE + 4 * M))

    def test_calendar_coverage_and_utc_normalization(self):
        self.assertEqual(utc_ms('2026-11-30T19:00:00+09:00'), BASE)
        with self.assertRaises(ValueError):
            utc_ms('2026-11-30T10:00:00')
        special = Calendar(BASE - 60 * M, BASE + 60 * M,
                           (Session(BASE - 60 * M, BASE + 60 * M, 'shifted'),), {PERIOD: 60})
        slot = special.closed_slots(PERIOD, BASE + M, 1)[-1]
        self.assertEqual(slot.open_ms, BASE - 4 * M)
        self.assertEqual(slot.close_ms, BASE + M)
        self.assertEqual(self.check(now=calendar().verified_until_ms).status, Status.INVALID_MARKET_DATA)

    def test_overrides_by_symbol_timeframe_session(self):
        self.validator = MarketDataValidator({EUR.symbol: calendar()}, (
            Override({'scan_quote_age_s': 18}, symbol='EURUSD', timeframe=PERIOD, session='regular'),
            Override({'scan_quote_age_s': 1}, timeframe=PERIOD),
        ))
        now = BASE + 1_000
        self.assertEqual(self.check(quote=Quote(now - 16_000, 1, 1.01)).thresholds.scan_quote_age_s, 18)
        self.assertEqual(self.check(quote=Quote(now - 16_000, 1, 1.01)).status, Status.VALID)
        with self.assertRaises(ValueError):
            Override({'retry_s': 0})

    def test_entry_quote_and_signal_at_rollover(self):
        expected = BASE - 5 * M
        now = BASE + 4_000
        self.assertTrue(self.check(now=now, quote=Quote(now - 3000, 1, 2),
                                   entry=True, expected_open_ms=expected).valid)
        self.assertEqual(self.check(now=now, quote=Quote(now - 3001, 1, 2),
                                    entry=True, expected_open_ms=expected).status, Status.STALE_QUOTE)
        self.assertEqual(self.check(now=BASE + 5 * M, entry=True,
                                    expected_open_ms=expected).status, Status.STALE_CANDLE)

    def test_daily_context_uses_latest_completed_candle_after_reopening(self):
        closed = utc_ms("2026-11-02T21:29:55Z")
        opened = utc_ms("2026-11-01T22:00:00Z")
        now = utc_ms("2026-11-02T22:00:20Z")
        reopen = utc_ms("2026-11-02T22:00:05Z")
        local = Calendar(opened, now + 60 * M, (
            Session(opened + 5000, closed, "first"),
            Session(reopen, now + 60 * M, "reopen"),
        ), {"D1": 17 * 3600, "H1": 0}, {"D1": "America/New_York"})
        limits = {**DEFAULTS, "D1": replace(DEFAULTS["H1"], candle_grace_s=20)}
        validator = MarketDataValidator({"EURUSD": local}, thresholds=limits)
        bar = item(opened=opened, requested=closed)
        clock = ClockReading(now, True, 0)
        quote = Quote(now, 1, 1.02)
        self.assertEqual(validator.validate("EURUSD", "D1", clock=clock, quote=quote,
                                            candles=[bar]).status, Status.WAITING_FOR_CANDLE)
        self.assertTrue(validator.validate("EURUSD", "D1", clock=clock, quote=quote,
                                           candles=[bar], context_only=True).valid)
        self.assertEqual(validator.validate("EURUSD", "D1", clock=clock, quote=quote,
                                            context_only=True).status, Status.MISSING_CANDLE)
        self.assertEqual(validator.validate("EURUSD", "H1", clock=clock, quote=quote).status,
                         Status.WAITING_FOR_CANDLE)
        closed_clock = ClockReading(closed + 5000, True, 0)
        self.assertEqual(validator.validate("EURUSD", "D1", clock=closed_clock, quote=quote,
                                            candles=[bar], context_only=True).status, Status.MARKET_CLOSED)

    def test_local_daily_grid_tracks_23_and_25_hour_days(self):
        for opened, closed in (("2026-03-07T22:00:00Z", "2026-03-08T21:00:00Z"),
                               ("2026-10-31T21:00:00Z", "2026-11-01T22:00:00Z")):
            with self.subTest(closed=closed):
                start, end = utc_ms(opened), utc_ms(closed)
                value = Calendar(start, end + 2 * 60 * M, (Session(start, end + 60 * M, "continuous"),),
                                 {"D1": 17 * 3600}, {"D1": "America/New_York"})
                self.assertEqual(value.closed_slots("D1", end - 1, 1), ())
                slot, = value.closed_slots("D1", end, 1)
                self.assertEqual((slot.open_ms, slot.close_ms), (start, end))

    def test_local_h4_alignment_tracks_the_broker_winter_shift(self):
        stamps = [utc_ms(value) for value in ("2026-10-30T13:00:00Z", "2026-10-30T21:00:00Z",
                                              "2026-11-01T22:00:00Z", "2026-11-02T06:00:00Z")]
        first, last, reopen, cutoff = stamps
        value = Calendar(first, cutoff + M,
                         (Session(first, last, "summer"), Session(reopen, cutoff + M, "winter")),
                         {"H4": 3600}, {"H4": "America/New_York"})
        slots = value.closed_slots("H4", cutoff, 4)
        self.assertEqual([slot.open_ms for slot in slots], [first, first + 240 * M, reopen, reopen + 240 * M])


class GateTests(TestCase):
    def setUp(self):
        self.now = BASE + 500
        self.monotonic = 42
        self.validator = MarketDataValidator({'EURUSD': calendar(), 'XAUUSD': calendar()})
        self.feed = Mock()
        self.analyze = Mock(return_value={'bias_v2': 'BULLISH'})
        self.logs = []

    def clock(self):
        return ClockReading(self.now, True, 8)

    def step(self, elapsed_s):
        self.monotonic += elapsed_s
        self.now += int(elapsed_s * 1000)

    def payload(self, bars=(), *, quote_ms=None):
        return {'candles': [asdict(bar) for bar in bars],
                'quote': asdict(Quote(self.now if quote_ms is None else quote_ms, 1, 1.01))}

    def gate(self, ledger, series=(EUR,), lookback=1, analyze=None):
        return BiasDiagnostics(self.validator, self.feed, self.clock, series=series, lookback=lookback,
                               ledger=ledger, stream='test', analyze=analyze or self.analyze,
                               emit=self.logs.append, monotonic=lambda: self.monotonic)

    def test_wait_retry_missing_late_recovery_and_dedup_after_reconnect_and_restart(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'claims.sqlite3'
            with closing(ScanLedger(path)) as ledger:
                gate = self.gate(ledger)
                self.feed.read.return_value = {EUR: self.payload()}
                self.assertEqual(gate.poll()[0].status, Status.WAITING_FOR_CANDLE)
                self.assertEqual(gate.poll(), [])
                self.step(2)
                gate.poll()
                self.assertEqual(len(self.logs), 1)
                self.step(9)
                self.assertEqual(gate.poll()[0].status, Status.MISSING_CANDLE)
                self.assertEqual(self.logs[-1]['retry_count'], 2)
                self.analyze.assert_not_called()
                self.step(2)
                self.feed.read.return_value = {EUR: self.payload([item(requested=self.now - 10)])}
                self.assertTrue(gate.poll()[0].valid)
                self.assertIsNotNone(self.logs[-1]['recovery_timestamp'])
                self.assertTrue(self.logs[-1]['observed_after_grace'])
                self.analyze.assert_called_once()
                self.step(3)
                self.feed.read.side_effect = ConnectionError()
                self.assertEqual(gate.poll()[0].status, Status.INVALID_MARKET_DATA)
                self.step(2)
                self.feed.read.side_effect = None
                self.feed.read.return_value = {EUR: self.payload([item()])}
                self.assertTrue(gate.poll()[0].valid)
                self.analyze.assert_called_once()
            with closing(ScanLedger(path)) as restarted:
                self.assertTrue(self.gate(restarted).poll()[0].valid)
                self.analyze.assert_called_once()

    def test_simultaneous_timeframes_isolate_failure(self):
        selected = tuple(Series('EURUSD', period) for period in DEFAULTS) + (Series('XAUUSD', 'M5'),)
        self.now = BASE + 4000
        self.feed.read.return_value = {
            selected[0]: self.payload([item()], quote_ms=BASE - 3000),
            selected[1]: self.payload([item(BASE - 15 * M)], quote_ms=BASE - 3000),
            selected[2]: self.payload([item(BASE - 60 * M)], quote_ms=BASE - 3000),
            selected[3]: self.payload([]),
        }
        with closing(ScanLedger(':memory:')) as ledger:
            results = self.gate(ledger, selected).poll()
        self.assertEqual([result.status for result in results],
                         [Status.STALE_QUOTE, Status.VALID, Status.VALID, Status.WAITING_FOR_CANDLE])
        self.assertEqual(self.analyze.call_count, 3)
        self.assertEqual(self.logs[0]["bias_diagnostic"], {"bias_v2": "BULLISH"})
        self.assertTrue(self.logs[0]["quote_stale"])
        self.assertNotIn("bias_diagnostic", self.logs[-1])

    def test_stale_quote_analysis_survives_quote_refresh_and_restart(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'claims.sqlite3'
            with closing(ScanLedger(path)) as ledger:
                gate = self.gate(ledger)
                self.feed.read.return_value = {EUR: self.payload([item()], quote_ms=self.now - 5001)}
                self.assertEqual(gate.poll()[0].status, Status.STALE_QUOTE)
                self.assertEqual(self.logs[-1]["bias_diagnostic"], {"bias_v2": "BULLISH"})
                self.assertTrue(self.logs[-1]["quote_stale"])
                self.assertEqual(gate.preflight(EUR, BASE - 5 * M).status, Status.STALE_QUOTE)
                self.step(2)
                self.feed.read.return_value = {EUR: self.payload([item()])}
                self.assertTrue(gate.poll()[0].valid)
                self.assertTrue(gate.preflight(EUR, BASE - 5 * M).valid)
                self.assertEqual(self.logs[-1]["bias_diagnostic"], {"bias_v2": "BULLISH"})
                self.assertFalse(self.logs[-1]["quote_stale"])
            with closing(ScanLedger(path)) as restarted:
                self.feed.read.return_value = {EUR: self.payload([item()], quote_ms=self.now - 5001)}
                self.assertEqual(self.gate(restarted).poll()[0].status, Status.STALE_QUOTE)
                self.assertEqual(self.logs[-1]["bias_diagnostic"], {"bias_v2": "BULLISH"})
                self.analyze.assert_called_once()

    def test_old_analysis_is_hidden_if_completed_candle_input_is_revised(self):
        with closing(ScanLedger(':memory:')) as ledger:
            gate = self.gate(ledger)
            self.feed.read.return_value = {EUR: self.payload([item()])}
            self.assertTrue(gate.poll()[0].valid)
            self.step(2)
            self.feed.read.return_value = {EUR: self.payload([item(close=1.015)], quote_ms=self.now - 5001)}
            self.assertEqual(gate.poll()[0].status, Status.STALE_QUOTE)
            self.assertNotIn("bias_diagnostic", self.logs[-1])
            self.assertEqual(self.logs[-1]["candle_analysis_status"], "REVISED_INPUT")
            self.analyze.assert_called_once()

    def test_quote_age_boundary_preserves_candle_diagnostics_on_every_timeframe(self):
        for timeframe, minutes in (("M5", 5), ("M15", 15), ("H1", 60)):
            with self.subTest(timeframe=timeframe), closing(ScanLedger(':memory:')) as ledger:
                self.analyze.reset_mock()
                series = Series("EURUSD", timeframe)
                gate = self.gate(ledger, (series,))
                closed = item(BASE - minutes * M)
                limit = DEFAULTS[timeframe].scan_quote_age_s * 1000
                self.feed.read.return_value = {series: self.payload([closed], quote_ms=self.now - limit)}
                self.assertTrue(gate.poll()[0].valid)
                self.step(DEFAULTS[timeframe].retry_s)
                self.feed.read.return_value = {series: self.payload([closed], quote_ms=self.now - limit - 1)}
                self.assertEqual(gate.poll()[0].status, Status.STALE_QUOTE)
                self.assertEqual(self.logs[-1]["candle_analysis_status"], "AVAILABLE")
                self.assertTrue(self.logs[-1]["quote_stale"])
                self.analyze.assert_called_once()

    def test_stale_quote_never_admits_missing_or_invalid_candle_history(self):
        for bars, expected in (([], Status.WAITING_FOR_CANDLE),
                               ([item(close=2)], Status.INVALID_MARKET_DATA)):
            with self.subTest(status=expected), closing(ScanLedger(':memory:')) as ledger:
                self.feed.read.return_value = {EUR: self.payload(bars, quote_ms=self.now - 5001)}
                self.assertEqual(self.gate(ledger).poll()[0].status, expected)
                self.assertNotIn("bias_diagnostic", self.logs[-1])
        self.analyze.assert_not_called()

    def test_quote_becomes_stale_during_analysis_and_fresh_quote_recovers(self):
        original_quote = self.now
        self.feed.read.return_value = {EUR: self.payload([item()], quote_ms=original_quote)}
        self.analyze.side_effect = lambda candles: self.step(4)
        with closing(ScanLedger(':memory:')) as ledger:
            gate = self.gate(ledger)
            self.assertTrue(gate.poll()[0].valid)
            result = gate.preflight(EUR, BASE - 5 * M)
            self.assertEqual(result.status, Status.STALE_QUOTE)
            self.assertTrue(self.feed.read.call_args.args[0][0]['quote_only'])
            self.feed.read.return_value = {EUR: self.payload()}
            self.assertTrue(gate.preflight(EUR, BASE - 5 * M).valid)

    def test_gated_bias_matches_existing_classifier_for_identical_history(self):
        validator = MarketDataValidator({'EURUSD': Calendar(
            BASE - 600 * M, BASE + 60 * M, (Session(BASE - 600 * M, BASE + 60 * M, 'regular'),), {PERIOD: 0})})
        rows = []
        for index in range(55):
            price = 1 + .0001 * index
            rows.append(Candle(BASE - (55 - index) * 5 * M, price, price + .00008, price - .00001,
                               price + .00005, 100, BASE, BASE + 10))
        self.feed.read.return_value = {EUR: self.payload(rows)}
        self.validator = validator
        existing = MarketBiasV2()
        with closing(ScanLedger(':memory:')) as ledger:
            result = self.gate(ledger, lookback=len(rows), analyze=existing.classify).poll()[0]
        self.assertTrue(result.valid)
        self.assertEqual(self.logs[-1]['bias_diagnostic'], existing.classify(rows))

    def test_calendar_file_is_environment_bound(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'calendar.json'
            path.write_text('{"environment":"demo","symbols":{}}')
            self.assertEqual(read_config(path, 'demo').calendars, {})
            with self.assertRaises(ValueError):
                read_config(path, 'live')


@skipUnless(shutil.which('node'), 'Node is needed for the cTrader transport integration.')
class TransportTests(TestCase):
    def setUp(self):
        fixture = ROOT / 'scripts/test_fixtures/ctrader_broker.mjs'
        environment = patch.dict(os.environ, {
            'NODE_OPTIONS': f'--import "{fixture}"',
            'CTRADER_CLIENT_ID': 'test-app', 'CTRADER_CLIENT_SECRET': 'test-secret',
            'CTRADER_ACCESS_TOKEN': 'test-token', 'CTRADER_ACCOUNT_ID': '',
        })
        environment.start()
        self.addCleanup(environment.stop)

    def test_node_stream_canonical_m5_quote_and_candles(self):
        plan = {'symbol': EUR.symbol, 'timeframe': EUR.timeframe, 'from_ms': BASE, 'count': 3,
                'quote_only': False}
        with closing(CTraderFeed('demo', (EUR.symbol,))) as feed:
            payload = feed.read([plan])[EUR]
            self.assertEqual(payload['quote']['ask'], 1.10002)
            self.assertEqual(payload['candles'][0]['tick_volume'], 13)
            self.assertEqual(payload['candles'][0]['open'], 1.1)
            self.assertEqual(payload['candles'][0]['open_ms'] % (5 * M), 0)
            quote_only = feed.read([dict(plan, quote_only=True)])[EUR]
            self.assertEqual(quote_only['candles'], [])
            self.assertEqual(quote_only['quote'], payload['quote'])

    def test_existing_snapshot_keeps_its_original_default_timeframes(self):
        command = ['node', 'scripts/ctrader_feed.mjs', '--demo', '--symbol', EUR.symbol, '--bars', '1']
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=True, timeout=15)
        payload = json.loads(result.stdout)
        self.assertTrue(payload['complete'])
        self.assertEqual(list(payload['series'][0]['candles']), ['M15', 'H1', 'H4', 'D1'])

    def test_symbol_schedule_retains_partial_holidays(self):
        command = ['node', 'scripts/ctrader_feed.mjs', '--demo', '--symbol-schedule', '--symbol', 'EURUSD']
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=True, timeout=15)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['broker'], 'Test Broker')
        self.assertEqual(payload['environment'], 'demo')
        symbol = payload['symbols'][0]
        self.assertEqual(symbol['scheduleTimeZone'], 'America/New_York')
        self.assertEqual(symbol['schedule'], [{'startSecond': 61200, 'endSecond': 489600}])
        self.assertEqual(symbol['holiday'][0]['startSecond'], 64800)
        self.assertEqual(symbol['holiday'][0]['endSecond'], 86400)
