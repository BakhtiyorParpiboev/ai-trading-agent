"""ATR and structural risk evidence for a human-reviewed trade plan."""

from decimal import Decimal, localcontext
from fractions import Fraction
from types import SimpleNamespace

from market.bias import validated
from market.data_validation import utc_label, utc_ms
from market.setup_rules import RISK_BPS, atr, num, pivots, risk_budget

ENTRY_TIMEFRAMES = {"5M": "M5", "15M": "M15", "1H": "H1"}


def number(value):
    """Format values for evidence. Risk and grid decisions use exact fractions."""
    value = num(value)
    with localcontext() as context:
        context.prec = 28
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def risk_basis(rows, *, timeframe, direction, signal_ms, closes):
    if timeframe not in RISK_BPS or direction not in ("LONG", "SHORT"):
        raise ValueError("Expected an entry timeframe and a valid trade direction.")
    if len(rows) < 15 or len(closes) != len(rows) or closes[-1] != signal_ms:
        raise ValueError("ATR(14) requires 15 completed entry-timeframe candles through the signal close.")
    opens = [row.open_ms for row in rows]
    if (any(first >= second for first, second in zip(opens, opens[1:]))
            or any(opened >= closed or closed > signal_ms for opened, closed in zip(opens, closes))
            or any(closed > following for closed, following in zip(closes, opens[1:]))):
        raise ValueError("Invalid or future candle boundaries in risk evidence.")
    validated(rows[-15:])
    volatility = atr(rows)
    side = -1 if direction == "LONG" else 1
    swings = pivots(rows, side)
    swing = None
    if swings:
        index, price = swings[-1]
        swing = dict(price=number(side * price), open_utc=utc_label(opens[index]),
                     confirmed_utc=utc_label(closes[index + 2]))
    return {
        "timeframe": timeframe,
        "signal_utc": utc_label(signal_ms),
        "atr_method": "SMA",
        "atr_period": 14,
        "atr_price": number(volatility),
        "atr_exact": str(volatility),
        "atr_first_open_utc": utc_label(opens[-14]),
        "atr_previous_close_utc": utc_label(closes[-15]),
        "structural_swing": swing,
    }


def proposal_basis(proposal):
    basis = proposal.evidence.get("risk_basis")
    if basis is not None:
        return basis
    timeframe = ENTRY_TIMEFRAMES.get(proposal.trigger_timeframe)
    series = proposal.evidence.get("series", {}).get(timeframe, {})
    bars = series.get("candles", ())
    closes = series.get("closes")
    if not bars or not closes:
        raise ValueError("Proposal lacks a verified entry-timeframe candle history for ATR.")
    return risk_basis([SimpleNamespace(**row) for row in bars], timeframe=timeframe,
                      direction=proposal.direction, signal_ms=utc_ms(proposal.proposed_at.isoformat()),
                      closes=closes)


def round_grid(value, step, *, upward):
    ticks = value / step
    whole = -(-ticks.numerator // ticks.denominator) if upward else ticks.numerator // ticks.denominator
    return whole * step


def size_lots(cash_budget, loss_per_lot, min_lot, lot_step, max_lot, setup):
    """Round down on the broker grid, including both equal range exits."""
    size_increment = lot_step if setup == "continuation" else 2 * lot_step
    minimum = min_lot if setup == "continuation" else 2 * min_lot
    lots = round_grid(min(cash_budget / loss_per_lot, max_lot), size_increment, upward=False)
    if lots < minimum:
        lots = Fraction(0)
    return lots


def trade_plan(*, basis, direction, setup, entry, balance, account_currency, price_step,
               value_per_price_unit_per_lot, cost_per_lot, min_lot, lot_step, max_lot,
               atr_buffer=None, manual_sl=None, manual_tp1=None, manual_tp2=None, first_obstacle=None):
    if setup not in ("continuation", "sideways") or direction not in ("LONG", "SHORT"):
        raise ValueError("Expected continuation or sideways and a valid trade direction.")
    timeframe = basis["timeframe"]
    entry, tick = num(entry), num(price_step)
    multiplier, cost = num(value_per_price_unit_per_lot), num(cost_per_lot)
    min_lot, lot_step, max_lot = map(num, (min_lot, lot_step, max_lot))
    currency = account_currency.strip().upper()
    if (min(entry, tick, multiplier, min_lot, lot_step) <= 0 or cost < 0 or max_lot < min_lot
            or min_lot % lot_step or entry % tick or len(currency) != 3 or not currency.isascii()
            or not currency.isalpha()):
        raise ValueError("Invalid entry, price grid, lot limits or account-currency cost inputs.")
    sign = 1 if direction == "LONG" else -1
    cash_budget = risk_budget(balance, timeframe)
    buffer = num(atr_buffer) if atr_buffer is not None else None
    volatility = Fraction(basis["atr_exact"])
    if (buffer is not None and buffer < 0) or volatility <= 0:
        raise ValueError("ATR must be positive and its buffer cannot be negative.")

    swing = basis["structural_swing"]
    if manual_sl is not None:
        stop = num(manual_sl)
    elif swing is not None and buffer is not None:
        stop = round_grid(num(swing["price"]) - sign * buffer * volatility, tick, upward=sign < 0)
    else:
        raise ValueError("Provide a manual SL, or an ATR buffer multiplier and a confirmed structural swing.")
    distance = sign * (entry - stop)
    if not (stop > 0 and distance > 0) or stop % tick:
        raise ValueError("SL must be on the loss side of entry and match the broker price increment.")

    loss_per_lot = distance * multiplier + cost
    if setup == "continuation":
        if manual_tp2 is not None:
            raise ValueError("Continuation uses a single take-profit level.")
        # A net 2R win covers twice the net stop loss plus the winning trade's costs.
        suggested_tp1 = round_grid(entry + sign * (2 * distance + 3 * cost / multiplier),
                                   tick, upward=sign > 0)
        suggested_tp2 = None
    else:
        suggested_tp1 = round_grid(entry + sign * distance / 2, tick, upward=sign > 0)
        suggested_tp2 = entry + sign * distance
    tp1 = num(manual_tp1) if manual_tp1 is not None else suggested_tp1
    tp2 = num(manual_tp2) if manual_tp2 is not None else suggested_tp2
    targets = [tp1] if tp2 is None else [tp1, tp2]
    if (any(target <= 0 or sign * (target - entry) <= 0 or target % tick for target in targets)
            or (tp2 is not None and sign * (tp2 - tp1) <= 0)):
        raise ValueError("Targets must be ordered on the reward side and match the price increment.")
    gross_reward_per_lot = sign * (sum(targets) / len(targets) - entry) * multiplier
    net_rr = (gross_reward_per_lot - cost) / loss_per_lot

    lots = size_lots(cash_budget, loss_per_lot, min_lot, lot_step, max_lot, setup)
    obstacle = num(first_obstacle) if first_obstacle is not None else None
    if obstacle is not None and sign * (obstacle - entry) <= 0:
        raise ValueError("The first obstacle must be in the trade direction from entry.")
    flags = []
    if not lots:
        flags.append("MINIMUM_LOT_EXCEEDS_BUDGET_OR_LIMIT")
    if swing is not None and sign * (stop - num(swing["price"])) > 0:
        flags.append("SL_INSIDE_STRUCTURAL_SWING")
    if setup == "continuation" and net_rr < 2:
        flags.append("NET_RRR_BELOW_2")
    if setup == "sideways" and (tp1, tp2) != (suggested_tp1, suggested_tp2):
        flags.append("SIDEWAYS_TARGETS_DO_NOT_MATCH_0_5R_AND_1R")
    if obstacle is not None and sign * (obstacle - targets[-1]) <= 0:
        flags.append("INSUFFICIENT_TARGET_ROOM")
    return dict(
        status="NEEDS_REVIEW" if flags or obstacle is None else "CALCULATED",
        entry_authorized=False, setup=setup, direction=direction, basis=basis, flags=flags,
        stop_source="manual" if manual_sl is not None else "structural_swing_with_atr_buffer",
        target_source="manual" if manual_tp1 is not None or manual_tp2 is not None else "strategy_rule",
        atr_buffer_multiple=number(buffer) if buffer is not None else None,
        structural_clearance="unverified" if obstacle is None else "provided",
        first_obstacle=number(obstacle) if obstacle is not None else None,
        entry=number(entry), sl=number(stop), tp1=number(tp1),
        tp2=number(tp2) if tp2 is not None else None, net_reward_risk=number(net_rr),
        account_currency=currency, balance=number(balance), risk_bps=RISK_BPS[timeframe],
        risk_cash_limit=number(cash_budget), risk_cash_used=number(lots * loss_per_lot),
        risk_cash_per_lot=number(loss_per_lot), cost_per_lot=number(cost),
        value_per_price_unit_per_lot=number(multiplier), lots=number(lots),
        price_step=number(tick), lot_step=number(lot_step), min_lot=number(min_lot),
        max_lot=number(max_lot), lots_per_exit=number(lots / 2 if setup == "sideways" else lots),
    )
