# Feed recovery runbook

**Status:** Draft. Use this checklist to test recovery; it does not certify a live feed or a deployed scan gate. The current repo has a CSV backfill command and offline replay runner. The backfill checkpoint tracks import progress, not scanner readiness.

## Diagnose and recover

1. Keep affected scanning blocked. Capture the UTC evaluation time, mode, provider, instrument, intervals, failed check, and last accepted quote or completed candle. Record expected versus observed coverage. Do not record credentials or share restricted raw feed data.
2. Confirm the source and configuration. Check the evaluation clock, quote event timestamps, price side, and applicable session schedule before calling a closure a gap. Do not substitute another provider or fill missing candles with placeholders.
3. Inspect committed data and the checkpoint. For authorized CSV data, see the `backfill_candles` instructions in [README](../../README.md); for offline replay, use the [documented replay procedure](../research/mvp-feed-evaluation.md#offline-replay-procedure). A gap at or before a checkpoint needs a deliberate repair: normal resume skips that range. Do not reset a checkpoint or overwrite stored data just to clear an alert.
4. Revalidate the entire required window, including the recovered range, against the [feed quality contract](../feed-quality-contract.md). Confirm that the scanner consumes the validated inputs and reports a blocked outcome while any required check fails. Resume only after the checks pass; if they cannot be verified, leave scanning blocked and log the blocker.

## Restart verification

| Scenario | Expected result |
| --- | --- |
| Restart with an outdated quote or a missing in-session candle | Affected scanning remains blocked, with the correct reason. |
| Restore only part of the required data | Scanning stays blocked even if import or connectivity reports success. |
| Supply all valid required inputs, including retries of previously committed records | Coverage is complete, retries do not add duplicate records, and the gate permits scanning. |
| Restart again without introducing faults | Startup checks run again; valid data makes the scan eligible without duplicating history. |

Save the scenario, commands, fixture or dataset reference, before/after gate outcomes, and mode in [Validation](../validation/). Link the evidence from [Completed tasks](../completed-tasks.md) only for behavior actually verified. Route unresolved failures to [Issues and human review](../review-required.md).
