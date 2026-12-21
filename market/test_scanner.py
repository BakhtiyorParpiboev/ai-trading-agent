from dataclasses import asdict, replace
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase

from market.data_validation import (
    Calendar, Candle, ClockReading, DURATION_MS, Quote, Session, utc_ms,
)
from market.models import Proposal
from market.scanner import FrozenLine, VERSION, scan_replay

END = utc_ms('2026-09-01T00:00:00Z')


def snapshot(short=False):
    start = END - 101 * DURATION_MS['D1']
    calendar = Calendar(start, END + 86400000, (Session(start, END + 86400000, 'synthetic'),),
                        {tf: 0 for tf in ('M5', 'H1', 'H4', 'D1')})
    candles = {}
    for tf in calendar.alignment_seconds:
        rows = []
        for i, slot in enumerate(calendar.closed_slots(tf, END, 1 if tf == 'M5' else 100)):
            p = 100 + i if tf != 'H1' else 100
            o, h, l, c, volume = p, p+2, p-1, p+1, 100
            if tf == 'H1':
                if i in (89, 94):
                    h = 120 if i == 89 else 115
                if i == 99:
                    o, h, l, c, volume = 109, 115, 108, 112, 150
            if short:
                o, h, l, c = 300-o, 300-l, 300-h, 300-c
            rows.append(Candle(slot.open_ms, o, h, l, c, volume, slot.close_ms, slot.close_ms))
        candles[tf] = rows
    h1 = candles['H1']
    line = FrozenLine('SHORT' if short else 'LONG', h1[89].open_ms, h1[94].open_ms,
                      h1[99].open_ms, '1', 20, '1.5')
    return dict(symbol='EURUSD', feed='synthetic/bid', calendar=calendar,
                clock=ClockReading(END, True, 0), quote=Quote(END, 110, 111),
                candles=candles, line=line)


class ScannerTests(TestCase):
    def test_new_instrument_labels(self):
        for symbol, label in [('BTCUSD', 'BTC/USD'), ('SPX500', 'SPX500')]:
            _, proposal = scan_replay(**dict(snapshot(), symbol=symbol))
            self.assertEqual(proposal.instrument, label)

    def test_command_twice(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.json'
            path.write_text(json.dumps(snapshot(), default=asdict))
            for expected in ('created', 'existing'):
                out = StringIO()
                call_command('scan_replay', str(path), stdout=out)
                self.assertTrue(out.getvalue().startswith(expected))
        row = Proposal.objects.get()
        self.assertEqual(row.rule_version, VERSION)
        self.assertEqual(row.proposed_at.timestamp()*1000, END)
        self.assertEqual(row.confirmation_status, 'PENDING')
        self.assertEqual(row.evidence['upper'], 111)
        self.assertEqual(row.evidence['comparison_mean'], 100)
        self.assertEqual(row.evidence['bias']['H4']['bias_v2'], 'BULLISH')
        self.assertEqual(len(row.evidence['anchors']), 2)

    def test_short_and_forming_bar(self):
        data = snapshot(True)
        h1 = data['candles']['H1']
        h1.append(replace(h1[-1], open_ms=END, tick_volume=9999))
        _, proposal = scan_replay(**data)
        self.assertEqual(proposal.direction, 'SHORT')
        self.assertEqual(proposal.evidence['trigger']['tick_volume'], 150)
        self.assertEqual(proposal.evidence['directional_wick'], 3)

    def test_rejections(self):
        for change in (dict(close=111), dict(high=116), dict(open=111.5),
                       dict(close=109), dict(tick_volume=149), dict(close=110)):
            with self.subTest(change=change):
                data = snapshot()
                rows = data['candles']['H1']
                rows[-1] = replace(rows[-1], **change)
                self.assertIsNone(scan_replay(**data)[1])
        data = snapshot()
        rows = data['candles']['H1']
        rows[-2] = replace(rows[-2], high=114, close=113)
        self.assertEqual(scan_replay(**data)[0], 'prior close invalidated line')
        self.assertFalse(Proposal.objects.exists())

    def test_context(self):
        for tf in ('H4', 'D1'):
            data = snapshot()
            data['candles'][tf] = snapshot(True)['candles'][tf]
            self.assertEqual(scan_replay(**data)[0], 'blocked by context')

    def test_bad_inputs(self):
        for tf in ('H1', 'M5', 'D1', 'H4'):
            data = snapshot()
            data['candles'][tf].pop()
            with self.assertRaisesRegex(ValueError, tf):
                scan_replay(**data)
        data = snapshot()
        rows = data['candles']['H1']
        rows[-1] = replace(rows[-1], requested_ms=END-1)
        with self.assertRaisesRegex(ValueError, 'WAITING'):
            scan_replay(**data)
        for freeze in (END, rows[96].open_ms):
            data = snapshot()
            data['line'] = replace(data['line'], frozen_ms=freeze)
            with self.assertRaises(ValueError):
                scan_replay(**data)
        self.assertFalse(Proposal.objects.exists())

    def test_stale_quote_visible_only_for_review(self):
        data = snapshot()
        data['quote'] = replace(data['quote'], source_ms=END-20000)
        _, proposal = scan_replay(**data)
        self.assertEqual(proposal.evidence['series']['H1']['status'], 'STALE_QUOTE')
        self.assertEqual(proposal.confirmation_status, 'PENDING')

    def test_revisions_do_not_replace_evidence(self):
        data = snapshot()
        scan_replay(**data)
        data['line'] = replace(data['line'], volume_window=10)
        with self.assertRaisesRegex(ValueError, 'frozen settings'):
            scan_replay(**data)
        data = snapshot()
        rows = data['candles']['H1']
        rows[-1] = replace(rows[-1], tick_volume=160)
        with self.assertRaisesRegex(ValueError, 'revised H1'):
            scan_replay(**data)
        original = Proposal.objects.get().evidence
        self.assertEqual(original['trigger']['tick_volume'], 150)
        self.assertEqual(original['line']['volume_window'], 20)

    def test_tied_pivot_and_gap(self):
        data = snapshot()
        rows = data['candles']['H1']
        rows[93] = replace(rows[93], high=115)
        with self.assertRaisesRegex(ValueError, 'unique local'):
            scan_replay(**data)
        data = snapshot()
        rows = data['candles']['H1']
        rows[-1] = replace(rows[-1], open=112, low=112, close=114)
        self.assertIsNone(scan_replay(**data)[1])

    def test_clock_and_quote_cutoff(self):
        data = snapshot()
        data['clock'] = ClockReading(END, False, None)
        with self.assertRaisesRegex(ValueError, 'synchronized'):
            scan_replay(**data)
        data = snapshot()
        data['quote'] = Quote(END+1, 100, 101)
        with self.assertRaisesRegex(ValueError, 'cutoff'):
            scan_replay(**data)
