# Demo risk gate

[Example limits](risk-limits.example.json) and the [synthetic account](../../scripts/test_fixtures/demo-risk.json)
show the input schema. Use your own verified account data and limits.
The four instrument spread caps, exposure caps and snapshot ages in the
example are illustrative. No automatic account synchronization is configured.

## Sizing

Use decimal strings and integer UTC milliseconds. The H1 and M15 risk limits
are in basis points of account balance. They may be tightened below the
project ceilings of 40 and 20 respectively. Use the LONG ask or SHORT bid as
entry and a stop executable on the opposite side. An already crossed stop
blocks sizing. The entry-to-stop distance includes the spread.

A LONG stop must be strictly below the bid. A SHORT stop must be strictly
above the ask. The stop price must also be on the contract's price grid.
The demo commands record a failed stop check in `output/demo-risk-audit/`
with the evaluated inputs and `result.policy_version`.

For these four linear USD-quoted instruments, units_per_lot is the USD
change in lot value per unit price move. Use the broker contract multiplier
for an index. Supply round_trip_cost_per_lot in account currency for fees
and estimated slippage, excluding the spread already in the distance.
The loss per lot equals distance times units_per_lot times account currency
per USD, plus costs. Divide the cash budget by the loss per lot, cap at the
broker maximum and round down. A sideways trade needs two equal valid exits.

The minimum lot must be a positive multiple of the broker's lot step.
A continuation trade uses that step for its total size. A sideways trade
uses twice that step and requires at least twice the minimum lot.
If the budget or broker cap cannot cover the minimum size, the result has
zero lots. The demo commands record these blocks and invalid lot grids in
`output/demo-risk-audit/` with the policy version and inputs for replay.

USD accounts use a rate of one. Otherwise provide a conversion object with
pair, bid, ask and source_ms. A USD/EUR loss uses the ask to acquire USD.
An EUR/USD conversion uses the reciprocal bid. Crosses requiring another
currency block the check. Rate and price timestamps must be current.

## Missing conversion quotes

For a non-USD account, a missing conversion object or an absent, null or
blank required field blocks sizing with reason `missing_conversion_quote`.
The `missing` list names the affected fields. Both `check_demo_risk` and
demo `setup_entry_preflight` save one JSON file per such block under
`output/demo-risk-audit/`. Each file contains `result.policy_version`,
the checks, the proposal ID when applicable, and `evaluated_inputs` for
replay with `check_risk(**record["evaluated_inputs"])`. New records also store
the version in `evaluated_inputs.policy_version`. Replay rejects unsupported
versions and accepts older records that lack this field.
These local files include the account balance and omit account identifiers.
Missing conversion records omit positions because exposure checks have yet to run.

## Exposure and result

Provide the complete account positions list, including reserved exposure
for pending entries. Use one row per position with canonical symbol,
nonnegative remaining risk_cash and positive gross_notional in account
currency. Include costs in open risk. Use an empty list for a flat account.
Set positions_complete only after reconciling against the demo account.
The gate relies on the supplied snapshot and cannot detect omitted positions.

Checks compare existing exposure plus the entire proposed trade against
position count, per-symbol risk, portfolio risk and gross notional limits.
Opposing positions receive no offset. Limits are inclusive. Stale, missing,
future or invalid inputs block use. checks records observed values and caps.
blocked_by names failures. On a block, lots is zero even when calculated_lots
shows a hypothetical estimate. Read entry_authorized as false in every case.

## Manual demo preflight

```sh
.venv/bin/python manage.py setup_entry_preflight PROPOSAL_UUID \
  --calendar config/demo/broker-calendar.json --spread-history quotes.json \
  --risk-inputs account-snapshot.json --risk-limits reviewed-limits.json
```

The demo preflight requires both files and a confirmed proposal with a saved
stop_loss. A review draft does not substitute for that stop. Provide environment
demo, account, contract and any conversion in the snapshot. The command takes
direction, setup, symbol, stop and timeframe from the journal and uses the
current cTrader quote. It checks freshness after network I/O. The existing
relative spread history and review deadline still apply. Inspect the overall
preflight_passed plus market_checks and risk_checks. The independent risk
command uses the supplied quote and absolute spread cap only. Neither command
sends orders, changes the Telegram scanner, or approves a trade.
