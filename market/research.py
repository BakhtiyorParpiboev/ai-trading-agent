"""Post-decision replay only. No access to the scanner or order routing."""

from collections import defaultdict
from statistics import mean

from market.setup_rules import UNSEEN, num, partition


def resolve(entry, stop, bars, partial=False, target=None):
    """Resolve one complete post-entry window in units of initial risk."""
    unit = num(entry) - num(stop)
    if not unit or min(num(entry), num(stop)) <= 0:
        raise ValueError("Invalid entry or stop.")
    if partial and target is not None:
        raise ValueError("Sideways partial exits use frozen 0.5R and 1R levels.")
    target_r = (num(target) - num(entry)) / unit if target is not None else 1
    if target_r <= 0 or (target is not None and num(target) <= 0):
        raise ValueError("Target must be on the profit side.")
    outcomes = {"open"}
    used = []

    def visit(bar):
        low, high = num(bar["low"]), num(bar["high"])
        if not 0 < low <= high or bar["start"] >= bar["end"]:
            raise ValueError("Invalid execution bar.")
        ticks = bar.get("ticks", [])
        children = bar.get("children", [])
        if ticks and bar.get("complete_ticks"):
            times = [t[0] for t in ticks]
            prices = [num(t[1]) for t in ticks]
            if (
                times == sorted(set(times))
                and bar["start"] <= times[0] <= times[-1] < bar["end"]
                and min(prices) == low
                and max(prices) == high
            ):
                used.append("ticks")
                for price in prices:
                    apply(price, price)
                return
        if children and (
            children[0]["start"] == bar["start"]
            and children[-1]["end"] == bar["end"]
            and all(a["end"] == b["start"] for a, b in zip(children, children[1:]))
            and min(num(c["low"]) for c in children) == low
            and max(num(c["high"]) for c in children) == high
        ):
            used.append("lower")
            for child in children:
                visit(child)
            return
        used.append("ohlc")
        apply(low, high)

    def apply(low, high):
        worst, best = sorted((p - num(entry)) / unit for p in (low, high))
        stop_hit = worst <= -1
        for state in list(outcomes):
            if state not in ("open", "half"):
                continue
            outcomes.remove(state)
            if stop_hit:
                outcomes.add(-1 if state == "open" else -0.25)
            if best >= target_r:
                outcomes.add(0.75 if partial else float(target_r))
            if partial and best >= 0.5 and (best < 1 or stop_hit):
                # A continuous path to TP2 must cross TP1, but TP1 then
                # stop then TP2 is also possible inside an unordered bar.
                outcomes.add(-0.25 if stop_hit else "half")
            elif not stop_hit and best < target_r:
                outcomes.add(state)

    if any(a["end"] != b["start"] for a, b in zip(bars, bars[1:])):
        raise ValueError("Execution history gap or overlap.")
    for bar in bars:
        visit(bar)
    if outcomes & {"open", "half"}:
        return dict(status="unresolved", sources=used)
    return dict(
        status="ambiguous" if len(outcomes) > 1 else "resolved",
        worst_r=min(outcomes),
        best_r=max(outcomes),
        sources=used,
    )


def report(records, plan):
    groups = defaultdict(list)
    seen = set()

    def case_end(row):
        return max(row["end_ms"], row.get("exit_close_ms", row["end_ms"]))

    for r in sorted(records, key=case_end):
        phase = partition(r["start_ms"], case_end(r), plan)
        if r["id"] in seen or (phase == "test" and r.get("reviewed") is not False):
            raise ValueError("Duplicate or reviewed test case.")
        window = None
        if phase == "test":
            if r["status"] in ("resolved", "ambiguous") and r.get("exit_close_ms", -1) < r["start_ms"]:
                raise ValueError("Held-out exit requires an explicit exit close.")
            window = next((left, right) for left, right in UNSEEN if left <= r["start_ms"] < right)
        seen.add(r["id"])
        for arm in ["1.3", "1.5"] if r["setup"] == "line" else ["range"]:
            if arm == "range" or num(r["rvol"]) >= num(arm):
                groups[window, (phase, r["symbol"], r["tf"], r["session"], arm)].append(r)
    result = []
    for (window, key), group in groups.items():
        done = [r for r in group if r["status"] == "resolved"]
        net = [num(r["gross_r"]) - num(r["cost_r"]) for r in done]
        peak = balance = drawdown = streak = longest = 0
        for x in net:
            balance += x
            peak = max(peak, balance)
            drawdown = max(drawdown, peak - balance)
            streak = streak + 1 if x < 0 else 0
            longest = max(streak, longest)
        loss = sum(-x for x in net if x < 0)
        summary = dict(
            group=key,
            count=len(net),
            excluded=len(group) - len(net),
            win_rate=mean(x > 0 for x in net) if net else None,
            expectancy_r=float(mean(net)) if net else None,
            profit_factor=float(sum(x for x in net if x > 0) / loss) if loss else None,
            drawdown_r=float(drawdown),
            losing_streak=longest,
            costs_r=float(sum(num(r["cost_r"]) for r in done)),
            false_break_rate=mean(r["false_break"] for r in done) if done else None,
            missed_winners=sum(
                r["status"] == "missed" and num(r["gross_r"]) > num(r["cost_r"]) for r in group
            ),
        )
        if window is not None:
            summary["test_window_ms"] = window
        result.append(summary)
    return result
