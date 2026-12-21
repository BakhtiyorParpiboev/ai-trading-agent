# FQ-V2-09 · ATR, exit levels and size review

The H1 watcher and the sequential replay store entry-timeframe ATR(14) using the arithmetic mean of 14 true ranges and the preceding close. Only completed bars through the signal close are used. The risk record also includes the latest confirmed structural swing and its confirmation time. ATR measures price volatility. Spread and feed activity inform liquidity separately. [ATR reference](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/atr)

For a long draft, place the stop below the confirmed swing low by `ATR × buffer`. For a short draft, place it above the confirmed swing high. Round the stop outward to a valid price. The buffer is an explicit review input pending calibration. A manually selected stop replaces the draft value. Reviewers can also enter their own target prices and inspect any rule violations.

The account risk caps are 0.1% for M5 (V3), 0.2% for M15 and 0.4% for H1. Estimated loss per lot equals the stop distance times its account-currency price value per lot plus estimated round-trip costs per lot. Make the cost estimate consistent with the entry reference to avoid counting the spread twice. Round the position down to an allowed broker size. For sideways trades, size the entire position so that both 50% pieces meet the broker's minimum and increment. If the smallest supported size exceeds the budget, the calculator returns zero lots.

Healthy continuation proposes one target at a minimum of 2:1 net reward to risk. Sideways proposes 0.5R and 1R with equal quantities. Targets round outwards to the broker price increment, so a half-R level between ticks can move one fraction of a tick farther away. Reviewers can provide the first intervening level to check target room. An absent level leaves structural clearance unverified. Position sizing remains an estimate based on broker inputs, current balance, and costs.

## Review workflow

The command can show a candidate's frozen ATR and swing evidence, calculate a plan from supplied broker inputs, or save an editable draft without approving entry.

```sh
python manage.py review_trade_risk PROPOSAL_UUID
python manage.py review_trade_risk PROPOSAL_UUID --broker-inputs broker-inputs.json --atr-buffer 0.25
python manage.py review_trade_risk PROPOSAL_UUID --broker-inputs broker-inputs.json --entry 1.10000 --sl 1.09800 --tp1 1.10424 --save-draft
```

`broker-inputs.json` supplies `balance`, `account_currency`, `price_step`, `value_per_price_unit_per_lot`, `cost_per_lot`, `min_lot`, `lot_step`, and `max_lot`. Decimal strings preserve exact input precision. Use verified contract values, lot increments, account-currency conversion and estimated round-trip costs. All prices and the ATR buffer in the example are synthetic.

`--save-draft` updates only the pending proposal's risk draft. The original signal evidence and the approved SL/TP fields are preserved. The reviewer still records the final levels through the existing journal workflow, and the monitor follows the recorded approved levels after a manual entry.

## Synthetic verification

With a USD 10,000 balance, an H1 entry at 1.10000, ATR 0.00120, a confirmed swing at 1.09850, and a 0.25× example buffer, the draft SL is 1.09820. With USD 100,000 per full price unit per lot, USD 8 estimated round-trip costs per lot, and 0.01 lot increments, the target for 2R net is 1.10384. The size is 0.21 lot and estimated downside is USD 39.48 against a USD 40.00 limit. A human-selected SL at 1.09800 recalculates size to 0.19 lot and the suggested target to 1.10424.

Automated tests cover all three risk tiers, manual stop and target review, cost-aware net reward, lot limits, equal partial exits and unchanged approval fields after saving a draft. The archived holdout sources and checksums still match. The working tree's risk preview was verified with test fixtures.
