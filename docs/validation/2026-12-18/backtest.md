# H1 replay verification · December 18, 2026

[Development report](../2026-12-17/setup-evaluation-report-v2.md) · [Candidate evidence and hashes](../2026-12-17/setup-evaluation-report-v2.json)

## Reproduction

Run from the project root with the virtual environment active. Preserve the two original temporary inputs before running older scripts. The report records SHA-256 hashes of both files. The archived demo capture timestamp (2026-12-16 18:05:52.662 UTC), symbol counts (4,999 each), and H1 bounds match the December 17 report. No earlier signed hash was available. The files are local temporary inputs.

```sh
python -m unittest scripts.test_replay_setups scripts.test_quote_freshness
python manage.py test
python scripts/report_v2.py /tmp/history.json /tmp/replay_out.json docs/validation/2026-12-17
```

28 unit tests and 88 Django tests passed. The Django run used a disposable PostgreSQL 16 cluster over a private Unix socket. Two concurrent workers froze the same range and submitted the same scan. Both read the same result and only one setup and one pending proposal existed. This is synthetic evidence. No orders or deployment changes were made.

## Case results

| ID | Verification |
|---|---|
| BTV-01 | Before editing, a classifier probe returned the 08:00 H4 open at 10:00. Changing future H1 highs now leaves completed H4 and D1 rows unchanged. Tests cover the exact close, shortened session and missing member. Both freeze and trigger use scheduled closes. |
| BTV-04 | Development ends before November 1 UTC, an engineering cutoff. November 1–22 remains validation only. Quarantine November 23–December 18. Reserve December 21–27 and January 4–17 UTC, taking the first two full weeks of January. Cases including their exit close must stay within one window. Supply end_ms through the last observation and exit_close_ms for later fills. Tests reject overlap, the gap and reviewed cases. No unseen results yet. |
| BTV-08 | Missing Daily history blocked 1,886 EURUSD and 4,132 XAUUSD freeze attempts. Six EURUSD breaks failed the H4 recheck. Tests also cover opposing Daily bias and context-only ranges. |
| BTV-03 | Both local clocks use 20 prior dates with matching local hour. DST tests include the different fall transitions. All six EURUSD candidates had both samples. One passed both cutoffs. Range filters are descriptive subsets only. |
| BTV-05 | Simulate immediate acceptance of valid plans and rejection otherwise. Keep original bounds during monitoring. Two consecutive strict inside closes rearm a still-valid range. Expire after 48 formation bars, allowing a new formation only from expiry onward. Duplicate checkpoint replay, review, rejection and full exit were tested. Ambiguous exits release the lock only when every path is closed. |
| BTV-06 | Simulation uses the latest strict two-sided H1 pivot confirmed by two further closes before the trigger bar. The synthetic long selected 90 instead of the old extreme of 70. Missing and wrong-side stops are excluded. |
| BTV-07 | Apply full round-trip costs once against original risk. For H1 the model reserves 0.4% of balance including costs. Normalized size assumes unit price value and no lot rounding. No measured historical execution costs were available. |
| BTV-02 | With cost c in R, gross continuation reward is 2 + 3c, giving (reward − c)/(1 + c) = 2. Reject intervening confirmed H1 pivots from the preceding 100 bars. The sole volume-qualified line failed this proxy. Range halves retain 0.5R and 1R. Tests separate unresolved, ambiguous, full and partial exits. |

## Limits

The historical demo schedule is estimated from UTC buckets, New York 17:00 weekend boundaries and a gold maintenance hour. Retain gold observations at 21:00 UTC on March 16–18. There are 17 remaining XAUUSD gaps versus that model. Incomplete 100-bar windows block continuation. No XAUUSD line passed warm-up. Local ranges may still alert with incomplete context. The calendar, automatic origin and range selection, 48-bar line hold, swing and obstacle proxies, close-price entry and hypothetical fees limit interpretation. The earlier report used a different sample and rules. No live performance or independent validation follows from these results.
