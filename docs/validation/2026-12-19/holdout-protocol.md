# BTV-04 holdout protocol · frozen December 19, 2026

The rule version is `v2-frozen/2`. Use the existing `scan_replay` sequential engine and `replay_analysis` execution and reporting commands. The [archive](holdout-source.zip) preserves the sources used to freeze this version. Verify the working tree with `sha256sum --check docs/validation/2026-12-19/holdout-source.sha256` from the project root. If the working tree has changed, extract the source archive into a separate directory and use the pinned dependencies with a disposable database. Supply a verified broker calendar for the actual dataset and record its hash alongside the dataset hash.

| Partition | UTC interval, end excluded |
| --- | --- |
| Development | Before 2026-11-01 00:00Z |
| Validation | 2026-11-01 00:00Z through 2026-11-23 00:00Z |
| Quarantined exposure | 2026-11-23 00:00Z through 2026-12-19 00:00Z |
| Holdout 1 | 2026-12-21 00:00Z through 2026-12-28 00:00Z |
| Holdout 2 | 2027-01-04 00:00Z through 2027-01-18 00:00Z |

Use `plan = {"validation_ms": 1793491200000, "test_ms": 1797811200000}`. Apply both H1 setups to EURUSD and XAUUSD. Lock the V2 rules from the archived scope, including H1 risk of 0.4% of balance, continuation reward to risk at least 2:1 after costs, and 50% exits at 0.5R and 1R for ranges. Compare both preset London and New York continuation RVOL thresholds (1.3 and 1.5) without changing the cutoff or gating ranges on RVOL. Confirm all reviewer decisions at the replay cutoff. Save the original formation, timestamps and reviewer decisions separately from outcomes.

Use one window per run and a clean replay database. Only test cases whose formation, trigger and complete resolution all fit within the same window. Earlier candles can initialize point-in-time indicators and volume baselines. Use them exclusively as past context and keep formation, entry and execution observations inside the test window. Quarantined observations may not produce cases, outcomes, threshold changes or summary rows. A case must be explicitly marked unreviewed before replay. An unresolved position at the window boundary is censored, and an exit outside the window is rejected. Report unresolved and ambiguous outcomes as exclusions. Report each window separately. Archive the list of input cases, rejection reasons and coverage status.

Use measured execution costs where paired quotes, fill benchmarks and fees are supported. Where the evidence is incomplete, report the missing inputs and label the already declared 0, 0.05 and 0.10R development scenarios if used to show sensitivity. Estimates and measured results need separate summaries. Calendar coverage, spread, and human approval requirements still apply. The native-bar timing investigation in the development report is diagnostic. For holdout decisions, use independently verified session and candle alignment for the intended account.

The test windows had yet to start at freeze time. This freeze covers source and rules. Record the data and calendar hashes once the test dataset can be collected.
