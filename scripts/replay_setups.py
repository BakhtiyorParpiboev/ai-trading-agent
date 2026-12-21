"""Development-only H1 replay. No order routing or human approval."""
import json
import sys
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from market.bias import MarketBiasV2, validated
from market.data_validation import Calendar, Session, utc_ms
from market.setup_rules import (
    RESERVED, UNSEEN, RISK_BPS, ZONES, crosses, line_zone, num, pivots, range_zone, trend, volume,
)

H = 3600000
VALIDATION = utc_ms("2026-11-01T00:00Z")
LABEL = {1: "BULLISH", -1: "BEARISH"}


@dataclass(frozen=True)
class Bar:
    open_ms: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    close_ms: int
    complete: bool = True


def demo_calendar(symbol, start, end, observed=()):
    """Estimated regular hours only. Extend through final UTC bucket."""
    start = start // (24 * H) * 24 * H
    end = (end // (24 * H) + 1) * 24 * H
    sessions = []
    zone = ZoneInfo("America/New_York")
    for ms in range(start, end, H):
        t = datetime.fromtimestamp(ms / 1000, zone)
        weekday = t.weekday()
        if weekday == 5 or (weekday == 4 and t.hour >= 17) or (weekday == 6 and t.hour < 17):
            continue
        if symbol == "XAUUSD" and t.hour == 17 and ms not in observed:
            continue
        if sessions and sessions[-1].close_ms == ms:
            sessions[-1] = replace(sessions[-1], close_ms=ms + H)
        else:
            sessions.append(Session(ms, ms + H, symbol))
    return Calendar(start, end, tuple(sessions), dict(H1=0, H4=0, D1=0))


def slots(calendar, tf):
    return calendar.closed_slots(tf, calendar.verified_until_ms, 10**6)


def load_h1(data, symbol, calendar=None):
    end = min(VALIDATION, RESERVED[0], utc_ms(data["fetchedAtUtc"]) + 1)
    rows = {}
    for r in data["series"][symbol]["candles"]:
        ms = r["open_ms"]
        if ms >= end:
            continue
        values = tuple(r[k] for k in ("open", "high", "low", "close", "tick_volume"))
        if rows.setdefault(ms, values) != values:
            raise ValueError("Conflicting H1 duplicate")
    calendar = calendar or demo_calendar(symbol, min(rows), end, rows)
    bars = [Bar(s.open_ms, *rows[s.open_ms], s.close_ms)
            for s in slots(calendar, "H1") if s.open_ms in rows and s.close_ms < end]
    accepted = {b.open_ms for b in bars}
    if any(ms + H < end and ms not in accepted for ms in rows):
        raise ValueError("H1 outside calendar")
    validated(bars)
    if any(b.tick_volume <= 0 for b in bars):
        raise ValueError("Invalid tick volume")
    return bars, calendar


def aggregate(h1, tf, calendar):
    """Only publish a bucket at its scheduled close. Flag missing H1 slots."""
    by_open = {b.open_ms: b for b in h1}
    expected = iter(slots(calendar, "H1"))
    slot = next(expected, None)
    out = []
    for bucket in slots(calendar, tf):
        members = []
        complete = True
        while slot and slot.open_ms < bucket.close_ms:
            if slot.open_ms < bucket.open_ms or slot.close_ms > bucket.close_ms:
                raise ValueError("H1 cannot represent this broker alignment")
            if slot.open_ms in by_open:
                members.append(by_open[slot.open_ms])
            else:
                complete = False
            slot = next(expected, None)
        if members:
            out.append(Bar(bucket.open_ms, members[0].open, max(b.high for b in members),
                           min(b.low for b in members), members[-1].close,
                           sum(b.tick_volume for b in members), bucket.close_ms, complete))
        elif out:
            out.append(Bar(bucket.open_ms, 0, 0, 0, 0, 0, bucket.close_ms, False))
    return out


def completed(rows, signal):
    return tuple(b for b in rows if b.close_ms <= signal)[-100:]


def native_context(h1, calendar, native, timeframe):
    """Check native Spotware demo context against H1 and use conservative closes."""
    hours = {"H4": 4, "D1": 24}[timeframe]
    zone = ZoneInfo("America/New_York")

    def bucket(stamp):
        local = datetime.fromtimestamp(stamp / 1000, zone)
        return stamp - ((local.hour - 17) % hours) * H

    observed = {}
    for row in native:
        stamp = utc_ms(row["openedAtUtc"])
        if stamp % H or bucket(stamp) != stamp or stamp in observed:
            raise ValueError(f"Unexpected native {timeframe} grid or duplicate")
        observed[stamp] = Bar(stamp, *(row[k] for k in ("open", "high", "low", "close", "tickVolume")),
                              stamp + hours * H)
    expected = {bucket(s.open_ms) for s in slots(calendar, "H1")}
    members = {}
    for b in h1:
        members.setdefault(bucket(b.open_ms), []).append(b)

    coverage = Counter()
    bars = []
    for stamp in sorted(expected | observed.keys()):
        close = stamp + hours * H
        if stamp < h1[0].open_ms or close > h1[-1].close_ms:
            continue
        bar = observed.get(stamp)
        h1_rows = members.get(stamp, [])
        if not bar:
            coverage["missing_native"] += 1
            bars.append(Bar(stamp, 0, 0, 0, 0, 0, close, False))
            continue
        observed_signature = (bar.open, bar.high, bar.low, bar.close, bar.tick_volume)
        if h1_rows:
            h1_signature = (h1_rows[0].open, max(row.high for row in h1_rows),
                            min(row.low for row in h1_rows), h1_rows[-1].close,
                            sum(row.tick_volume for row in h1_rows))
        else:
            h1_signature = None
        match = observed_signature == h1_signature
        coverage["matched" if match else "h1_mismatch"] += 1
        bars.append(replace(bar, complete=match))
    return bars, dict(coverage)


@lru_cache(maxsize=512)
def context(rows, directional):
    if len(rows) < 100 or not all(b.complete for b in rows):
        return None
    return trend(rows) if directional else MarketBiasV2().classify(rows)["bias_v2"]


def alignment(h4, d1, signal, expected=None):
    daily = context(completed(d1, signal), False)
    if daily is None:
        return None, "insufficient_daily_history"
    rows = completed(h4, signal)
    if len(rows) < 100 or not all(b.complete for b in rows):
        return None, "insufficient_h4_history"
    structure = context(rows, True)
    if not structure or (expected and expected != structure["sign"]):
        return None, "no_aligned_4h_structure"
    if daily == LABEL[-structure["sign"]]:
        return None, "daily_conflict"
    return dict(sign=structure["sign"], h4_bias=structure["bias"], d1_bias=daily), "aligned"


def freeze_line(h1, h4, d1, i):
    if i < 119:
        return None, "insufficient_h1_history"
    info, reason = alignment(h4, d1, h1[i].close_ms)
    if not info:
        return None, reason
    look = h1[i-99:i+1]
    origins = [idx for idx, _ in pivots(look, info["sign"])]
    for start in reversed(origins[:-1]):
        try:
            zone = line_zone(look, start, info["sign"])
        except ValueError:
            continue
        return dict(**zone, anchor=i-99+start, freeze_ms=h1[i].close_ms,
                    initial=info, frozen_index=i), "frozen"
    return None, "no_intact_line"


def line_break(h1, h4, d1, i, line):
    bar = h1[i]
    sign = line["sign"]
    center = num(line["first"]) + num(line["slope"]) * (i - line["anchor"])
    width = num(line["width"])
    if sign * num(bar.close) <= center + width:
        return None, "waiting"
    if not crosses(bar, sign, center-width, center+width):
        return None, "failed_first_break"
    info, reason = alignment(h4, d1, bar.close_ms, sign)
    if not info:
        return None, reason
    return dict(**info, line=line), "candidate"


def matched_volume(h1, i):
    result = {}
    for session in ZONES:
        try:
            result[session] = volume(h1[:i+1], session)
        except (ValueError, ZeroDivisionError):
            result[session] = None
    return result


def structural_stop(h1, i, sign):
    # Strict 2+2 pivot, known before the signal candle opened.
    for k in range(i-3, 1, -1):
        if pivots(h1[k-2:k+3], -sign):
            return dict(price=h1[k].low if sign == 1 else h1[k].high,
                        swing_ms=h1[k].open_ms, confirmed_ms=h1[k+2].close_ms)
    return None


def costs(spread=None, commission=None, slippage=None, source="estimated"):
    """Round-trip components in original risk units, weighted for total size."""
    parts = dict(spread=spread, commission=commission, slippage=slippage)
    if source not in ("estimated", "measured") or any(
            num(v) < 0 for v in parts.values() if v is not None):
        raise ValueError("Invalid execution costs")
    if None in parts.values():
        return dict(source="unavailable", components_r=parts, total_r=None)
    return dict(source=source, components_r=parts, total_r=float(sum(map(num, parts.values()))))


def plan_trade(h1, i, sign, kind, fees):
    entry = num(h1[i].close)
    swing = structural_stop(h1, i, sign)
    plan = dict(stop=swing, costs=fees, balance_risk_bps=RISK_BPS["H1"])
    if not swing:
        return dict(plan, status="no_stop")
    unit = sign * (entry - num(swing["price"]))
    if unit <= 0:
        return dict(plan, status="invalid_stop")
    if fees["total_r"] is None:
        return dict(plan, status="unknown_cost")
    cost = num(fees["total_r"])
    # Reserve execution costs inside the balance cap for the whole position.
    plan["size_per_balance_price_unit"] = float(
        RISK_BPS["H1"] / (10000 * unit * (1 + cost))
    )
    # (reward - cost) / (1 + cost) >= 2
    reward = 2 + 3 * cost if kind == "line" else 1
    target = entry + sign * unit * reward
    plan.update(target=float(target), reward_r=float(reward))
    if target <= 0:
        return dict(plan, status="invalid_target")
    if kind == "line":
        obstacles = [p for _, p in pivots(h1[max(0, i-100):i], sign) if p > sign * entry]
        plan.update(net_rr=float((reward-cost)/(1+cost)),
                    obstacle=float(sign * min(obstacles)) if obstacles else None)
        if obstacles and min(obstacles) < sign * target:
            return dict(plan, status="insufficient_room")
    else:
        plan.update(tp1=float(entry + sign * unit / 2))
    return dict(plan, status="planned")


def resolve_outcome(h1, i, sign, kind, plan, gaps=()):
    if plan["status"] != "planned":
        return dict(status=plan["status"])
    stop = num(plan["stop"]["price"])
    entry = num(h1[i].close)
    risk = entry - stop
    partial = kind == "range"
    half = False
    for j in range(i+1, len(h1)):
        if j in gaps:
            return dict(status="execution_gap")
        b = h1[j]
        low, high = sorted((num(p)-entry)/risk for p in (b.low, b.high))
        reward = num(plan["reward_r"])
        outcomes = set()
        if low <= -1:
            outcomes.add(-0.25 if half else -1)
            if partial and high >= num("0.5"):
                outcomes.add(-0.25)
        if high >= reward:
            outcomes.add(0.75 if partial else float(reward))
        if outcomes:
            exit_info = dict(exit_open_ms=b.open_ms, exit_close_ms=b.close_ms, exit_index=j,
                             worst_r=min(outcomes), best_r=max(outcomes))
            if len(outcomes) > 1:
                return dict(exit_info, status="ambiguous")
            gross = outcomes.pop()
            return dict(exit_info, status="resolved", gross_r=gross,
                        net_r=float(num(gross)-num(plan["costs"]["total_r"])))
        half |= partial and high >= num("0.5")
    return dict(status="unresolved", reached_tp1=half)


def range_step(state, h1, i):
    """JSON checkpoint scoped to one immutable H1 history and symbol."""
    if i <= state.get("last", -1):
        return None, "duplicate"
    if i != state.get("last", -1) + 1:
        raise ValueError("Nonsequential range replay")
    state["last"] = i
    if state.get("review") or i <= state.get("through", -1):
        return None, "locked"
    if "zone" in state and i - state["start"] > 48:
        del state["zone"]
        state.pop("inside", None)
        # Do not redraw from bars that predate expiry.
        state["earliest"] = i
    if "inside" in state:
        z = state["zone"]
        inside = num(z["low"]) < num(h1[i].close) < num(z["high"])
        state["inside"] = state["inside"] + 1 if inside else 0
        if state["inside"] == 2:
            del state["inside"]
        return None, "cooldown"
    if "zone" not in state:
        if i < 15:
            return None, "warmup"
        for start in range(max(state.get("earliest", 0), i-48), i-7):
            try:
                z = range_zone(h1[:i], start, "H1")
            except ValueError:
                continue
            state.update(zone=z, start=start, freeze_ms=h1[i-1].close_ms)
            break
        else:
            return None, "no_range"
    z = state["zone"]
    for sign, edge in [(1, num(z["high"])), (-1, -num(z["low"]))]:
        if crosses(h1[i], sign, edge, edge):
            state["review"] = True
            return dict(sign=sign, zone=z, freeze_ms=state["freeze_ms"]), "candidate"
    return None, "waiting"


def finish_review(state, outcome):
    if not state.pop("review", False):
        raise ValueError("No pending range review")
    # Simulate immediate rejection of invalid plans, otherwise monitor to exit.
    state["through"] = outcome.get("exit_index", state["last"])
    if outcome["status"] in ("execution_gap", "unresolved"):
        state["through"] = sys.maxsize
    state["inside"] = 0


def run_symbol(data, symbol, fees, calendar=None, *, native=None):
    h1, calendar = load_h1(data, symbol, calendar)
    coverage = {}
    higher = {}
    for timeframe in ("H4", "D1"):
        if native is None:
            higher[timeframe] = aggregate(h1, timeframe, calendar)
        else:
            higher[timeframe], coverage[timeframe] = native_context(h1, calendar, native[timeframe], timeframe)
    h4, d1 = higher["H4"], higher["D1"]
    index = {s.open_ms: i for i, s in enumerate(slots(calendar, "H1"))}
    gaps = {i for i in range(1, len(h1))
            if index[h1[i].open_ms] != index[h1[i-1].open_ms] + 1}
    reasons = {k: Counter() for k in ("freeze", "line", "range")}
    result = dict(h1=len(h1), first_ms=h1[0].open_ms, last_close_ms=h1[-1].close_ms,
                  gaps=len(gaps), reasons=reasons, line=[], range=[])
    if native is not None:
        result["native_coverage"] = coverage
    active = None
    state = {}
    for i, bar in enumerate(h1):
        if i in gaps:
            active = None
            if state.get("through", -1) < i:
                state = dict(last=i-1, earliest=i)
        if active is None:
            active, why = freeze_line(h1, h4, d1, i)
            reasons["freeze"][why] += 1
            line = None
        else:
            line, why = line_break(h1, h4, d1, i, active)
            if why == "waiting" and i-active["frozen_index"] >= 48:
                why = "expired"
            if why != "waiting":
                active = None
            reasons["line"][why] += 1
        breakout, why = range_step(state, h1, i)
        reasons["range"][why] += 1
        if breakout:
            breakout["context"] = {tf: context(completed(rows, bar.close_ms), False)
                                   for tf, rows in (("H4", h4), ("D1", d1))}
            breakout["incomplete"] = None in breakout["context"].values()
        for kind, candidate in (("line", line), ("range", breakout)):
            if not candidate:
                continue
            evidence = matched_volume(h1, i)
            sign = candidate["sign"]
            candidate.update(signal_ms=bar.close_ms, entry=bar.close, volume=evidence)
            result[kind].append(candidate)
            if kind == "line" and not any(v and v["passes"]["1.3"] for v in evidence.values()):
                candidate["outcome"] = dict(status="volume_excluded")
                continue
            plan = plan_trade(h1, i, sign, kind, fees)
            outcome = resolve_outcome(h1, i, sign, kind, plan, gaps)
            if outcome["status"] == "resolved":
                outcome["balance_return_pct"] = float(
                    num(outcome["net_r"]) * RISK_BPS["H1"] / (100 * (1 + num(fees["total_r"])))
                )
            candidate.update(plan=plan, outcome=outcome)
            if kind == "range":
                finish_review(state, outcome)
    return result


def replay(path):
    import hashlib
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    if (data["provider"], data["environment"], data["timeframe"]) != ("cTrader", "demo", "H1"):
        raise ValueError("Expected cTrader demo H1")
    fees = costs(0.03, 0.01, 0.01)
    return dict(version=2, source_sha256=hashlib.sha256(raw).hexdigest(),
                fetched=data["fetchedAtUtc"], phase="development", validation_ms=VALIDATION,
                quarantined=RESERVED, independent_test=UNSEEN, test_status="pending", scenario_costs=fees,
                symbols={s: run_symbol(data, s, fees) for s in ("EURUSD", "XAUUSD")})


if __name__ == "__main__":
    print(json.dumps(replay(sys.argv[1])))
