# Feed quality contract

**Status:** Draft for implementation and review. This specifies expected behavior, not deployed behavior. Provider-specific settings must be verified before enabling a live scan.

The read-only cTrader diagnostics implement the M5, M15, and H1 checks
described in the [deterministic validation report](validation/2026-12-01/deterministic-market-validation.md).
Production use still requires a verified broker calendar and collector clock,
plus integration with the reviewed strategy workflow.

## Required inputs

Before implementing a check, identify the scan inputs it protects: provider, instrument, price side, candle intervals, required lookback, and whether quotes or other fields are mandatory. Validate the actual inputs the scan will consume against a single evaluation time in UTC. For replay, use the configured cutoff rather than the wall clock, and do not use data beyond that cutoff.

For the MT5 demo pilot, test terminal connection, synchronized series, and the latest expected completed M15, H1, H4, and Daily bars for EUR/USD and XAU/USD. Check candle delivery after close, including the broker session and holiday schedule. Capture bid and ask together for entry spread. Treat sub-second timestamp disagreement as a diagnostic for the MT5 candle pilot. V2 sends trigger notifications after the trigger candle closes. [V2 decision sequence](../MVP_SCOPE.md#decision-sequence-and-audit-record)

| Task | Rule | Expected behavior |
| --- | --- | --- |
| FQ-01 | Quote freshness | Measure age from the source event timestamp, not the last receipt or heartbeat. Flag missing or invalid timestamps and timestamps too far in the future. An old quote cannot authorize a scan that requires a fresh quote. |
| FQ-02 | Duplicate records | Identify candles by provider, instrument, interval, price side, and opening time; use the provider's event identity for quotes when available. Equal prices alone do not imply duplication. Flag repeated records without counting them twice; conflicting values for one identity are unusable until resolved. Respect the [existing replay input rules](research/mvp-feed-evaluation.md#offline-replay-procedure). |
| FQ-03 | Missing candles | Compare completed candles in the required lookback against the provider's expected session schedule, including breaks, holidays, shortened sessions, and daylight-saving shifts. A scheduled closure or forming candle is not a gap. Do not fabricate candles or assume continuous trading. If the schedule is unknown, coverage is unverified. |
| FQ-04 | Inconsistent prices | Reject missing, non-finite, or non-positive required prices and OHLC values whose low/high do not contain open and close. Check crossed bid/ask only on comparable quote observations. Do not reject a price move solely for being large without an agreed rule. |
| FQ-05 | Restart recovery | Begin blocked. Restore committed state, reconcile the required lookback with the source, and rerun checks. Being connected or having a checkpoint does not prove that required data is usable. |
| FQ-06 | Scan gating | Block affected scans if any required input is invalid, missing, stale, or unverified. Report the reason and affected series. Data-quality failures must not look like successful scans with no setups. |
| FQ-V2-07 | Quote age during candle review | Show the assessment of valid completed candles when only the quote is stale. Keep the stale status visible and require a fresh quote at entry preflight. [Local verification](validation/2026-12-19/fq-v2-07-stale-quote.md) |

For each result, record the mode (synthetic, replay, or live), evaluation time, affected series, failed check, and available evidence. Distinguish a flag that leaves a usable input (for example, a safely discarded retry) from a failure that invalidates a required input.

## Open settings

Before live sign-off, confirm the required inputs per scan, source timestamp semantics, session calendar source, and duplicate/revision rules. Verify the approved starting thresholds on the intended server. Keep unresolved choices in [Issues and human review](review-required.md). See the [decision log](decisions.md) for agreed choices and the [recovery runbook](runbooks/feed-recovery.md) for verification scenarios.

Before testing directional continuation and sideways range breakout, freeze the applicable rules and replay each decision from data available at its trigger close. Record feed quality, spread evidence, frozen anchors or range boundaries, agent output, human assessment, and the later outcome separately in time. Preserve review reasons and missing-data flags for future reinforcement-learning research. Keep the prospective evaluation window held out from tuning.
