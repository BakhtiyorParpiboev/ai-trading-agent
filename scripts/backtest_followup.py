"""Summarize development replay with native Spotware higher-timeframe bars."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from replay_setups import Bar, H, VALIDATION, ZONES, costs, plan_trade, run_symbol, utc_ms
from report_v2 import metrics

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "docs/validation/2026-11-21/frozen"
COST_SCENARIOS = {
    "gross_reference": costs(0, 0, 0),
    "reference_estimate": costs(.03, .01, .01),
    "stress_estimate": costs(.06, .02, .02),
}


def read_capture(path):
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def reviewer_references(fees):
    results = {}
    for case in ("AU-09", "EU-13"):
        source, digest = read_capture(FROZEN / f"{case}-initial.json")
        bars = []
        for stamp, open_, high, low, close in source["bars"]:
            stamp = utc_ms(stamp + "+00:00")
            bars.append(Bar(stamp, open_, high, low, close, 0, stamp + H))
        results[case] = {
            "source_sha256": digest,
            "feed": source["source"],
            "review_scope": "line and structure; no approved stop or target",
            "entry": bars[-1].close,
            "signal_ms": bars[-1].close_ms,
            "plan": plan_trade(bars, len(bars) - 1, -1, "line", fees),
        }
    path = ROOT / "training-data/human-reviewed/healthy-trend/XAU-001/trade.json"
    sample, digest = read_capture(path)
    plan = sample["decision_time"]["plan"]
    results["XAU-001"] = {
        "source_sha256": digest,
        "feed": sample["instrument"]["chart_feed"],
        "timeframe": sample["decision_time"]["trigger"]["timeframe"],
        "entry": plan["entry"], "stop": plan["stop_loss"], "target": plan["take_profit"],
        "gross_rr": plan["planned_gross_reward_to_risk"],
        "comparison": "insufficient reward-to-risk under current rule; H1 cutoff unavailable",
    }
    return results


def summarize(result):
    summary = {"range": metrics(result["range"])}
    for session in ZONES:
        for threshold in ("1.3", "1.5"):
            summary[f"line/{session}/{threshold}"] = metrics(result["line"], session, threshold)
    return {
        "native_coverage": result.get("native_coverage"),
        "h1": result["h1"], "first_ms": result["first_ms"], "last_close_ms": result["last_close_ms"],
        "gaps": result["gaps"], "reasons": result["reasons"], "metrics": summary,
        "line_statuses_before_volume_filter": dict(Counter(
            row["outcome"]["status"] for row in result["line"]
        )),
    }


def compare(history, native):
    data, history_hash = read_capture(history)
    native_data, native_hash = read_capture(native)
    if (data["provider"], data["environment"], data["timeframe"]) != ("cTrader", "demo", "H1"):
        raise ValueError("Expected cTrader demo H1 history")
    if (native_data["provider"], native_data["environment"], native_data["broker"]) != ("cTrader", "demo", "Spotware"):
        raise ValueError("Expected native Spotware demo context")
    if native_data["end"] != VALIDATION:
        raise ValueError("Native capture must end at the development boundary")
    output = {
        "phase": "development", "history_sha256": history_hash, "native_sha256": native_hash,
        "native_fetched_at": native_data["fetchedAtUtc"], "cost_scenarios": COST_SCENARIOS,
        "legacy_calendar_reference": {}, "native_scenarios": {},
        "reviewer_references": reviewer_references(COST_SCENARIOS["reference_estimate"]),
    }
    for symbol in ("EURUSD", "XAUUSD"):
        output["legacy_calendar_reference"][symbol] = summarize(
            run_symbol(data, symbol, COST_SCENARIOS["reference_estimate"])
        )
        output["native_scenarios"][symbol] = {
            label: summarize(run_symbol(data, symbol, fees, native=native_data["series"][symbol]))
            for label, fees in COST_SCENARIOS.items()
        }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.history, args.native), indent=2))
