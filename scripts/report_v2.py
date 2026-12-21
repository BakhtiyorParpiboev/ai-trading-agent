"""Compare development-only replay with the archived, contaminated baseline."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

from replay_setups import VALIDATION, ZONES, load_h1, replay


def metrics(items, session=None, threshold=None):
    excluded = Counter()
    selected = []
    for item in items:
        if session:
            rv = item["volume"][session]
            if not rv or not rv["passes"][threshold]:
                excluded["missing_volume" if not rv else "below_threshold"] += 1
                continue
        selected.append(item["outcome"])
    for o in selected:
        if o["status"] != "resolved":
            excluded[o["status"]] += 1
    resolved = sorted((o for o in selected if o["status"] == "resolved"),
                      key=lambda o: o["exit_close_ms"])
    values = [o["net_r"] for o in resolved]
    peak = balance = dd = 0
    for x in values:
        balance += x
        peak = max(peak, balance)
        dd = max(dd, peak-balance)
    return dict(signals=len(selected), resolved=len(values), exclusions=dict(excluded),
                estimated_mean_r=round(mean(values), 4) if values else None,
                win_rate=round(mean(x > 0 for x in values), 4) if values else None,
                drawdown_r=round(dd, 4) if values else None)


def legacy(rows, triggers, fee):
    """Only retain old signals with observed exits before the cutoff."""
    result = []
    for old in triggers:
        i = old["trigger_index"]
        if i >= len(rows):
            continue
        if rows[i].open_ms != old["signal_ms"]:
            raise ValueError("Legacy input mismatch")
        o = old["outcome"]
        j = i + o.get("bars_held", len(rows))
        if j >= len(rows):
            outcome = dict(status="censored")
        else:
            outcome = dict(o, exit_close_ms=rows[j].close_ms)
            if o["status"] == "resolved":
                outcome["net_r"] = o["gross_r"] - fee
        result.append(dict(outcome=outcome))
    return result


def main(history, archived, directory):
    run = replay(history)
    data = json.loads(Path(history).read_bytes())
    raw = Path(archived).read_bytes()
    run["legacy_sha256"] = hashlib.sha256(raw).hexdigest()
    old = json.loads(raw)["symbols"]
    fee = run["scenario_costs"]["total_r"]
    lines = [
        "# H1 development replay · v2",
        "",
        "The cTrader demo sample ends before 2026-11-01 UTC. November 1–22 is left out "
        "for validation. November 23–December 18 is quarantined. No independent test ran.",
        "",
        "Each simulated round trip costs 0.05R (0.03 spread, 0.01 commission, 0.01 slippage). "
        "These are sensitivity assumptions. Win rate, mean and peak-to-trough drawdown "
        "use resolved net outcomes in exit order. A dash means no eligible outcomes.",
        "",
        "| Symbol | Setup and comparison | Signals | Resolved | Mean net R | Win rate | Drawdown R | Exclusions |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for symbol, result in run["symbols"].items():
        rows, _ = load_h1(data, symbol)
        assert rows[-1].close_ms < VALIDATION
        summary = result["summary"] = {}
        for kind in ("line", "range"):
            baseline = legacy(rows, old[symbol][kind]["triggers"], fee)
            summary[kind+" v1"] = metrics(baseline)
            if kind == "range":
                summary["range v2"] = metrics(result[kind])
            for session in ZONES:
                for threshold in ("1.3", "1.5"):
                    label = f"{kind} {session} {threshold}×"
                    summary[label] = metrics(result[kind], session, threshold)
        for label, m in summary.items():
            fields = [symbol, label, m["signals"], m["resolved"], m["estimated_mean_r"],
                      m["win_rate"], m["drawdown_r"],
                      ", ".join(f"{k} {v}" for k,v in m["exclusions"].items()) or "—"]
            lines.append("| " + " | ".join("—" if x is None else str(x) for x in fields) + " |")
    lines.extend([
        "",
        "The v1 rows reuse old signals with known timing leakage and apply the same hypothetical "
        "fee once. They are diagnostic only. The original full-period counts are in the "
        "[December 17 report](setup-evaluation-report.md).",
        "",
        "London and New York are alternative local clocks for the same candidates across all hours. "
        "The groups overlap. Range v2 has no volume gate. Its threshold rows are experimental subsets. "
        "Exclusions count candidates filtered before signal and signals without a resolved result.",
        "",
        "See the [verification note](../2026-12-18/backtest.md) for data limitations and simulation rules.",
    ])
    base = Path(directory) / "setup-evaluation-report-v2"
    base.with_suffix(".json").write_text(json.dumps(run, indent=2) + "\n")
    base.with_suffix(".md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
