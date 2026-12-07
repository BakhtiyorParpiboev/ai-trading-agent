# FQ-01 quote freshness validation

Covers the second half of the FQ-01 acceptance check: a quote beyond the
freshness limit is flagged and a fresh quote passes. The capture half (bid,
ask, and source time from the MT5 demo) was completed earlier; see the
[2026-11-25 quote check](../2026-11-25/mt5-quote-check.md) and its saved
captures.

## What was implemented

`scripts/quote_freshness.py` adds `evaluate_quote_freshness()` and a frozen
`FreshnessPolicy`. It applies the contract rule for FQ-01:

- Age is measured from the source event timestamp (`tick_time_msc`), not the
  last receipt or heartbeat.
- Missing, non-integer, zero, negative, or out-of-range timestamps are flagged
  as `missing_source_timestamp` or `invalid_source_timestamp`.
- A source time ahead of the evaluation time by more than the tolerance is
  flagged as `future_source_timestamp`.
- A quote older than the limit is flagged `stale`.
- Only a `fresh` result has `authorizes_scan = True`. No flagged result can
  authorize a scan.

The freshness limit, future-clock tolerance, and source UTC offset are all
caller-supplied. The module hard-codes no pilot freshness threshold, because
the maximum quote age and future-clock tolerance are unresolved (see the
[feed-quality contract open settings](../../feed-quality-contract.md#open-settings))
and the broker clock offset is still an open FQ-01 diagnostic (see
[Issues and human review](../../review-required.md)). The evaluator converts
the source timestamp to UTC with an explicit offset rather than guessing one.

## Verification

Run from the project root:

```sh
python -m unittest scripts.test_quote_freshness -v
```

Result: 19 tests, all passing. The suite drives the evaluator with real
captured OANDA demo rows from
[mt5-quote-capture-USDCHF-1795608237.csv](../2026-11-25/mt5-quote-capture-USDCHF-1795608237.csv)
and with synthetic edge cases. The captured rows carry a genuine MT5 source
timestamp, so age is measured from the real source event using the documented
UTC+02:00 pilot conversion (`source_offset_seconds = -7200`).

Worked example on the first captured USD/CHF row (bid 0.83197, ask 0.83212,
`tick_time_msc = 1795615435741`), with a 5-second limit and 2-second future
tolerance:

| Evaluation time | Age (s) | Check | Fresh | Authorizes scan |
| --- | ---: | --- | --- | --- |
| At read time | 1.259 | fresh | yes | yes |
| Read time + 60 s | 61.259 | stale | no | no |

The fresh quote passes; the same quote evaluated later is flagged stale and
cannot authorize a scan. The synthetic cases additionally cover the at-limit
boundary, missing and invalid timestamps, and future timestamps within and
beyond tolerance.

This is a synthetic-plus-captured verification of the freshness logic, not a
live-feed health claim. The thresholds used above are test values, not an
agreed pilot limit.

## Still open

- The agreed maximum quote age and future-clock tolerance are not yet decided.
  They must be chosen deliberately and recorded in the decision log, not
  hard-coded, before live sign-off.
- The broker clock offset diagnostic (source times observed ahead of the
  Ubuntu read clock in the repeat capture) still needs resolution before the
  absolute age distribution can be trusted for threshold selection.
