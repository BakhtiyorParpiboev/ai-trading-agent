"""Deterministic demo-only risk gate. All monetary decisions use exact fractions."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings

from market.instruments import INSTRUMENTS
from market.setup_rules import RISK_BPS, num
from market.trade_risk import number, size_lots


POLICY_VERSION = "demo-risk-v1"


def positive(value):
    result = num(value)
    if result <= 0:
        raise ValueError("Expected a positive amount")
    return result


def prices(quote):
    bid, ask = positive(quote["bid"]), positive(quote["ask"])
    if ask < bid:
        raise ValueError("Crossed quote")
    return bid, ask


def check_risk(snapshot, limits, now_ms, *, policy_version=POLICY_VERSION):
    if policy_version != POLICY_VERSION:
        raise ValueError(f"Unsupported demo risk policy version: {policy_version!r}")

    checks = []
    report = dict(entry_authorized=False, evaluated_ms=now_ms, checks=checks)

    def check(name, passed, **evidence):
        checks.append(dict(check=name, status="PASS" if passed else "BLOCK", **evidence))

    def fresh(name, data, limit):
        source = data["source_ms"]
        maximum = limits[limit]
        if type(source) is not int or source <= 0 or type(maximum) is not int or maximum <= 0:
            raise ValueError("Invalid timestamp or age limit")
        age = now_ms - source
        check(name, 0 <= age <= maximum, age_ms=age, max_age_ms=maximum)

    def cap(name, actual, maximum):
        check(name, actual <= maximum, actual=number(actual), maximum=number(maximum))

    def result():
        blocked = [row["check"] for row in checks if row["status"] == "BLOCK"]
        return dict(report, status="BLOCK" if blocked else "PASS", blocked_by=blocked,
                    lots="0" if blocked else report["calculated_lots"], policy_version=POLICY_VERSION)

    stage = "inputs"
    try:
        if type(now_ms) is not int or now_ms <= 0 or snapshot["environment"] != "demo":
            raise ValueError("Expected demo environment and UTC milliseconds")
        symbol, tf = snapshot["symbol"], snapshot["timeframe"]
        direction, setup = snapshot["direction"], snapshot["setup"]
        if (symbol not in INSTRUMENTS or tf not in ("H1", "M15") or direction not in ("LONG", "SHORT")
                or setup not in ("continuation", "sideways")):
            raise ValueError("Unsupported symbol, timeframe, direction or setup")
        report.update(symbol=symbol, timeframe=tf, direction=direction, setup=setup)
        stage = "limits"
        bps = positive(limits["risk_bps"][tf])
        cap("strategy_risk_bps", bps, RISK_BPS[tf])
        stage = "account"
        account = snapshot["account"]
        fresh("account_age", account, "max_account_age_ms")
        balance = positive(account["balance"])
        currency = account["currency"]
        if not (len(currency) == 3 and currency.isascii() and currency.isalpha() and currency.isupper()):
            raise ValueError("Invalid account currency")
        budget = balance * bps / 10000
        report.update(currency=currency, balance=number(balance), risk_bps=number(bps),
                      risk_cash_limit=number(budget))
        stage = "quote"
        quote = snapshot["quote"]
        if quote["symbol"] != symbol:
            raise ValueError("Quote symbol mismatch")
        fresh("quote_age", quote, "max_quote_age_ms")
        bid, ask = prices(quote)
        stage = "contract"
        contract = snapshot["contract"]
        if contract["symbol"] != symbol or contract["quote_currency"] != "USD":
            raise ValueError("Expected matching USD-quoted contract")
        tick = positive(contract["price_step"])
        try:
            minimum, step, maximum = (positive(contract[key]) for key in ("min_lot", "lot_step", "max_lot"))
            if minimum % step or maximum < minimum:
                raise ValueError("Minimum lot must be on the lot grid and within the maximum lot")
        except (KeyError, ValueError, ArithmeticError) as exc:
            check("contract", False, reason="invalid_lot_grid", detail=str(exc))
            return result()
        units = positive(contract["units_per_lot"])
        if bid % tick or ask % tick:
            raise ValueError("Invalid price grid")
        costs = num(contract["round_trip_cost_per_lot"])
        if costs < 0:
            raise ValueError("Negative fees or slippage")
        stage = "spread"
        cap("spread_ticks", (ask - bid) / tick, positive(limits["max_spread_ticks"][symbol]))
        stage = "conversion"
        rate = num(1)
        if currency != "USD":
            fx = snapshot.get("conversion")
            if fx is None:
                missing = ["conversion"]
            elif isinstance(fx, dict):
                missing = [f"conversion.{key}" for key in ("pair", "bid", "ask", "source_ms")
                           if fx.get(key) is None or not str(fx[key]).strip()]
            else:
                raise ValueError("Invalid conversion quote")
            if missing:
                check("conversion", False, reason="missing_conversion_quote", missing=missing)
                return result()
            fresh("conversion_age", fx, "max_conversion_age_ms")
            fx_bid, fx_ask = prices(fx)
            if fx["pair"] == "USD/" + currency:
                rate = fx_ask
            elif fx["pair"] == currency + "/USD":
                rate = 1 / fx_bid
            else:
                raise ValueError("Conversion pair does not connect USD and account currency")
        check("conversion", True, account_per_usd=number(rate))
        stage = "stop"
        stop = positive(snapshot["stop"])
        long = direction == "LONG"
        entry, exit_quote = (ask, bid) if long else (bid, ask)
        on_price_grid = stop % tick == 0
        beyond_exit_quote = stop < exit_quote if long else stop > exit_quote
        if not on_price_grid or not beyond_exit_quote:
            reason = "stop_already_triggered" if on_price_grid else "stop_off_price_grid"
            check("stop", False, reason=reason, entry=number(entry), stop=number(stop),
                  exit_quote=number(exit_quote), price_step=number(tick))
            return result()
        distance = abs(entry - stop)
        check("stop", True, distance=number(distance), entry=number(entry), stop=number(stop))
        stage = "size"
        loss = distance * units * rate + costs
        lots = size_lots(budget, loss, minimum, step, maximum, setup)
        risk = lots * loss
        legs = 2 if setup == "sideways" else 1
        sizing = dict(lots=number(lots), risk_cash=number(risk), minimum_lots=number(minimum * legs),
                      lot_increment=number(step * legs), maximum_lots=number(maximum))
        if lots == 0:
            sizing["reason"] = "minimum_lot_exceeds_budget_or_limit"
        check("size", lots > 0 and risk <= budget, **sizing)
        report.update(entry=number(entry), stop=number(stop), stop_distance=number(distance),
                      risk_cash_per_lot=number(loss), round_trip_cost_per_lot=number(costs),
                      risk_cash_used=number(risk), calculated_lots=number(lots))
        stage = "exposure"
        positions = account["positions"]
        if account["positions_complete"] is not True or not isinstance(positions, list):
            raise ValueError("Complete exposure snapshot required")
        existing = same_symbol = gross = num(0)
        max_positions = limits["max_positions"]
        if type(max_positions) is not int or max_positions < 0:
            raise ValueError("Invalid open position count limit")
        for position in positions:
            if not isinstance(position["symbol"], str) or not position["symbol"].strip():
                raise ValueError("Missing position symbol")
            amount = num(position["risk_cash"])
            if amount < 0:
                raise ValueError("Negative existing risk")
            existing += amount
            gross += positive(position["gross_notional"])
            name = position["symbol"].strip().upper().replace("/", "")
            if name == "US 500":
                name = "SPX500"
            if name == symbol:
                same_symbol += amount
        cap("open_positions", len(positions) + 1, max_positions)
        cap("total_risk_cash", existing + risk, balance * positive(limits["max_total_risk_bps"]) / 10000)
        cap("symbol_risk_cash", same_symbol + risk, balance * positive(limits["max_symbol_risk_bps"]) / 10000)
        cap("gross_notional", gross + lots * units * entry * rate,
            balance * positive(limits["max_gross_multiple"]))
    except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        check(stage, False, reason=f"Missing {exc}" if isinstance(exc, KeyError) else str(exc))

    return result()


def evaluate_demo_risk(snapshot, limits, now_ms, *, proposal_id=None):
    """Persist selected risk blocks at the command boundary."""
    report = check_risk(snapshot, limits, now_ms)
    recorded_checks = {
        "stop", "account_age", "quote_age", "conversion_age", "strategy_risk_bps",
        "spread_ticks", "open_positions", "total_risk_cash", "symbol_risk_cash", "gross_notional",
    }
    recorded_reasons = {"missing_conversion_quote", "invalid_lot_grid", "minimum_lot_exceeds_budget_or_limit"}
    checks = report["checks"]
    if (recorded_checks.isdisjoint(report["blocked_by"])
            and not any(row.get("reason") in recorded_reasons for row in checks)):
        return report

    def select(data, keys):
        if not isinstance(data, dict):
            return data
        return {key: data[key] for key in keys.split() if key in data}

    inputs = select(snapshot, "environment symbol timeframe direction setup stop")
    for key, fields in (
        ("account", "balance currency source_ms"),
        ("quote", "symbol bid ask source_ms"),
        ("contract", "symbol quote_currency price_step min_lot lot_step max_lot units_per_lot round_trip_cost_per_lot"),
    ):
        if key in snapshot:
            inputs[key] = select(snapshot[key], fields)
    checked = {row["check"] for row in checks}
    if "conversion" in checked and report["currency"] != "USD" and "conversion" in snapshot:
        inputs["conversion"] = select(snapshot["conversion"], "pair bid ask source_ms")
    policy = select(limits, "max_account_age_ms max_quote_age_ms max_conversion_age_ms")
    policy["risk_bps"] = {snapshot["timeframe"]: limits["risk_bps"][snapshot["timeframe"]]}
    if checked.intersection(("spread", "spread_ticks")) and "max_spread_ticks" in limits:
        policy["max_spread_ticks"] = select(limits["max_spread_ticks"], snapshot["symbol"])
    if "calculated_lots" in report:
        account = snapshot["account"]
        inputs["account"].update(select(account, "positions_complete"))
        if "positions" in account:
            positions = account["positions"]
            if isinstance(positions, list):
                positions = [select(position, "symbol risk_cash gross_notional") for position in positions]
            inputs["account"]["positions"] = positions
        policy.update(select(limits, "max_positions max_total_risk_bps max_symbol_risk_bps max_gross_multiple"))
    evaluated_inputs = dict(snapshot=inputs, limits=policy, now_ms=now_ms,
                            policy_version=report["policy_version"])
    record = dict(proposal_id=str(proposal_id) if proposal_id else None, result=report,
                  evaluated_inputs=evaluated_inputs)
    payload = json.dumps(record, allow_nan=False, sort_keys=True)
    directory = settings.BASE_DIR / "output" / "demo-risk-audit"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=directory, prefix=f"{now_ms}-", suffix=".tmp", delete=False) as log:
        temporary_path = Path(log.name)
        try:
            log.write(payload)
            log.close()
            temporary_path.replace(temporary_path.with_suffix(".json"))
        finally:
            temporary_path.unlink(missing_ok=True)
    return report
