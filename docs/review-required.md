# Issues and human review

| Task ID | State | Issue | Impact | Next action |
| --- | --- | --- | --- | --- |
| FQ-01 | Starting limits implemented | cTrader quote age, update gaps, and collector UTC offset were measured. The deterministic gate enforces the approved starting limits. The earlier MT5 clock discrepancy remains open for that feed. [cTrader timing evidence](validation/2026-12-01/ctrader-demo-timing.md#quote-freshness) · [MT5 repeat capture](validation/2026-11-25/mt5-quote-check.md#repeat-usdchf-capture) | Live freshness sign-off requires verification on the intended server. | Check the deployed collector clock and verify the [configured limits](decisions.md) in an open market session. |
| FQ-03 | Open, M15 rollover verified | The MT5 snapshot passed point-in-time checks on M15, H1, H4, and Daily. Both M15 bars were published about 4.5 seconds after one uninterrupted close. [Timing evidence](validation/2026-11-27/mt5-mvp-live.md#1830-seoul-m15-delivery-timing) | Full historical session coverage, the two setup replays, and live scan sign-off remain open. | Check replay windows against the broker calendar and sample additional closes where required. |
| FQ-05 | Open, terminal restart verified | The live reader blocked stale data after shutdown. MT5 reloaded the publisher on restart and bias resumed once the latest completed bars arrived. [Restart evidence](validation/2026-11-27/mt5-mvp-live.md#1815-seoul-m15-rollover-check) | Network interruption recovery remains unverified. | Test a network disconnect separately and confirm that output returns only when required completed bars are available. |
| FQ-07 | M15 and H1 rollover measured | The first historical response supplied the expected bar for both symbols at the 16:00 Seoul M15 and H1 boundary. [Timing evidence](validation/2026-12-01/ctrader-demo-timing.md#candle-delivery) | H4 and Daily rollover, confirmed deployment calendar coverage, and live disconnect recovery remain open. | Verify the new gate against the broker schedule and extend the checks from the intended server. |

Format: `Task ID | Open/resolved | Issue or question | Impact | Reviewer (if known) | Next action or resolution`

## V2 rules and deterministic validation

The strategy owner has reviewed the items below. Accepted policy is recorded
in the V2 scope. The existing validator is still the read-only implementation.
[V2 decision sequence](../MVP_SCOPE.md#decision-sequence-and-audit-record) · [Validator behavior](validation/2026-12-01/deterministic-market-validation.md)

| ID | Status | Decision and remaining work |
| --- | --- | --- |
| FQ-V2-01 | Decided | Keep human approval and manual order placement. Confirm opens the approval details and orders still require all existing checks. |
| FQ-V2-02 | Decided in part | Keep M5 in V2 for freshness and clock synchronization checks. M5 strategy support belongs to V3. H4/Daily broker alignment, history and freshness requirements remain open. |
| FQ-V2-03 | Decided | An M15 or H1 sideways breakout can alert with missing H4/Daily context. Mark context incomplete and describe any observed higher-timeframe sideways conditions. Existing alignment requirements still apply to directional continuation and H4 ranges. |
| FQ-V2-04 | Decided | Send the trigger alert after the candle closes. The earlier question about an intrabar alert’s quote and clock requirements no longer applies. Existing freshness and clock checks still govern the validated close and manual-entry preflight. |
| FQ-V2-05 | Decided in part | A qualifying trigger opens Reject, Wait, or Confirm. Wait keeps the candidate in review. On Confirm, the human records RRR, TP/SL zones and a short reason. The agent provides the proposed price and setup description, plus 1–100% quality scores. Score definitions, the maximum notification delay and reissuing notifications after interruption remain open. |
| FQ-V2-06 | Decided in part | A newer qualifying trigger takes review priority. The current preflight returns `STALE_CANDLE` when a later candle is expected, even if it does not qualify. Whether that stricter cutoff should change remains open. |
| FQ-V2-07 | Decided, implementation pending | Keep valid candle analysis visible and label the stale quote for human verification. Entry still requires a fresh quote at preflight. The current diagnostics stop on `STALE_QUOTE` before calling the classifier. |
| FQ-V2-08 | Decided, implementation pending | Identify the exact higher timeframe and missing volume evidence and let the human verify it and decide how to proceed. Preserve the setup's requirements for its trigger, history and qualifying volume. The current diagnostics validate one series at a time and do not yet assemble this human-review evidence. |
| FQ-V2-09 | Decided | The agent monitors frozen SL/TP levels and partial exits when available. The human takes over when the agent is unavailable. Implementation and verification of a monitoring handoff remain open. |
