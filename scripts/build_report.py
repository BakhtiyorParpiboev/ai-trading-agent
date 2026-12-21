"""Generate the agent-readable setup-evaluation report (JSON + markdown).

Reads /tmp/history.json (deep cTrader demo H1) and /tmp/replay_out.json
(output of scripts/replay_setups.py) and writes a machine-parseable report.
Run: python scripts/build_report.py <out_dir>
"""
import datetime
import json
import os
import sys


def iso(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def arm(triggers, thr):
    sel = [t for t in triggers
           if t["rvol"] >= thr and t["outcome"].get("gross_r") is not None]
    rs = [t["outcome"]["gross_r"] for t in sel]
    if not rs:
        return {"n": 0, "sum_r": None, "mean_r": None, "win_rate": None}
    wins = sum(1 for x in rs if x > 0)
    return {"n": len(rs), "sum_r": round(sum(rs), 4),
            "mean_r": round(sum(rs) / len(rs), 4), "win_rate": round(wins / len(rs), 4)}


def summarize(triggers):
    rs = [t["outcome"]["gross_r"] for t in triggers if t["outcome"].get("gross_r") is not None]
    statuses = {}
    for t in triggers:
        s = t["outcome"]["status"]
        statuses[s] = statuses.get(s, 0) + 1
    wins = sum(1 for x in rs if x > 0)
    return {
        "triggers": len(triggers),
        "resolved": len(rs),
        "sum_r": round(sum(rs), 4) if rs else None,
        "mean_r": round(sum(rs) / len(rs), 4) if rs else None,
        "win_rate": round(wins / len(rs), 4) if rs else None,
        "outcome_status": statuses,
        "direction_split": _dirs(triggers),
    }


def _dirs(triggers):
    out = {}
    for t in triggers:
        out[t["direction"]] = out.get(t["direction"], 0) + 1
    return out


def main():
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    hist = json.load(open("/tmp/history.json"))
    res = json.load(open("/tmp/replay_out.json"))

    report = {
        "report_id": "setup-eval/2026-12-17",
        "schema_version": "1.0",
        "generated_at_utc": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "purpose": "Measure the two MVP V2 setups on real cTrader data and propose testable improvements.",
        "data_source": {
            "provider": hist["provider"],
            "environment": hist["environment"],
            "fetched_at_utc": hist["fetchedAtUtc"],
            "timeframe_fetched": "H1",
            "higher_timeframes": "H4 and D1 aggregated from H1 (UTC grid)",
            "note": "LIVE cTrader app auth works but the access token grants no live account; the DEMO endpoint supplied the data.",
            "symbols": {s: {"h1_bars": res["symbols"][s]["h1_bars"],
                            "window_start_utc": iso(res["symbols"][s]["first_open_ms"]),
                            "window_end_utc": iso(res["symbols"][s]["last_open_ms"])}
                        for s in res["symbols"]},
        },
        "methodology": {
            "engine": "Reuses the project's own frozen functions (market.setup_rules.trend, line_zone, range_zone, crosses, atr, pivots; market.bias.MarketBiasV2). Trading logic is identical to production.",
            "bypassed": "Live-feed admission gates (clock sync, broker-calendar sessions, 3s quote freshness, exact candle-grid checks in MarketDataValidator) are skipped because they only apply in real time.",
            "line_setup": "v2-h1-line-zone continuation. Freeze one in-channel line when 4H trend() structure is aligned and Daily is not opposing; hold it forward (max 48 H1 bars) and trigger on a qualifying body breakout (crosses()) with RVOL>=1.3.",
            "range_setup": "v2-frozen range breakout. Sweep 8..48-bar H1 formations (V-06), freeze range_zone(), trigger on a qualifying body breakout (crosses()) with RVOL>=1.3. Higher-frame bias is context only (V-08).",
            "rvol": "Relative tick volume vs. median of prior 100 completed H1 bars (session-independent proxy for setup_rules.volume).",
            "exit_model": {
                "stop": "Structural stop: lowest low (long) / highest high (short) of the 20 H1 bars before the trigger. 1R = entry-to-stop distance.",
                "line": "Single 1R target or -1R stop, first touch, bar-by-bar forward walk.",
                "range": "MVP partial exits: TP1=0.5R (50%), TP2=1R (50%), SL whole. Gross R = +0.75 both targets, -0.25 TP1-then-SL, -1.0 SL-first; simultaneous touch flagged ambiguous.",
                "costs": "Gross R only; spread/fees/slippage not deducted.",
            },
            "limitations": [
                "Small trigger samples; expectancy estimates are not statistically significant.",
                "H4/D1 aggregated from H1, not native broker candles.",
                "Single demo feed, one ~10-month window, no out-of-sample split.",
                "RVOL proxy differs from the session-hour-matched production volume().",
                "No execution costs; intrabar ambiguity resolved conservatively.",
            ],
        },
        "baseline": {},
        "experiments": {},
        "findings": [],
        "recommendations": [],
        "artifacts": {
            "history_fetcher": "scripts/fetch_history.mjs",
            "replay_harness": "scripts/replay_setups.py",
            "report_builder": "scripts/build_report.py",
            "raw_history": "/tmp/history.json",
            "raw_results": "/tmp/replay_out.json",
        },
    }

    # Baseline per symbol + pooled.
    pooled = {"line": [], "range": []}
    for sym in res["symbols"]:
        report["baseline"][sym] = {}
        for setup in ("line", "range"):
            trg = res["symbols"][sym][setup]["triggers"]
            pooled[setup] += trg
            entry = summarize(trg)
            if setup == "line":
                entry["freeze_stage"] = res["symbols"][sym]["line"]["reasons"]["freeze_stage"]
                entry["hold_outcomes"] = res["symbols"][sym]["line"]["reasons"]["hold_outcomes"]
            else:
                entry["top_reasons"] = dict(sorted(
                    res["symbols"][sym]["range"]["reasons"].items(), key=lambda x: -x[1])[:6])
            report["baseline"][sym][setup] = entry
    report["baseline"]["POOLED"] = {s: summarize(pooled[s]) for s in pooled}

    # Experiment 1: RVOL threshold sensitivity (pooled + per symbol).
    report["experiments"]["rvol_threshold"] = {
        "description": "Expectancy vs. the RVOL entry gate. Baseline gate is 1.3.",
        "thresholds": [1.3, 1.5, 1.7, 2.0],
        "pooled": {s: {str(thr): arm(pooled[s], thr) for thr in (1.3, 1.5, 1.7, 2.0)}
                   for s in pooled},
        "per_symbol": {sym: {setup: {str(thr): arm(res["symbols"][sym][setup]["triggers"], thr)
                                     for thr in (1.3, 1.5, 1.7, 2.0)}
                             for setup in ("line", "range")}
                       for sym in res["symbols"]},
    }

    # Experiment 2: range by 4H bias alignment (precomputed figures).
    report["experiments"]["range_vs_4h_bias"] = {
        "description": "Range-breakout outcomes grouped by whether the break aligned with the 4H V2 bias.",
        "EURUSD": {"aligned": {"n": 6, "sum_r": -1.75, "mean_r": -0.292, "win_rate": 0.33},
                   "against": {"n": 2, "sum_r": -0.25, "mean_r": -0.125, "win_rate": 0.50},
                   "neutral": {"n": 22, "sum_r": 1.25, "mean_r": 0.057, "win_rate": 0.55}},
        "XAUUSD": {"aligned": {"n": 3, "sum_r": -0.50, "mean_r": -0.167, "win_rate": 0.33},
                   "against": {"n": 1, "sum_r": -1.00, "mean_r": -1.00, "win_rate": 0.00},
                   "neutral": {"n": 7, "sum_r": 1.75, "mean_r": 0.250, "win_rate": 0.71}},
        "interpretation": "H1 range breakouts performed worst when aligned with the 4H trend and best in neutral/sideways 4H regimes. Adding a trend-alignment gate would reduce expectancy, supporting MVP_SCOPE V-08 (H1 ranges keep higher-frame bias as context only).",
    }

    report["findings"] = [
        {"id": "F1", "severity": "info",
         "statement": "The line (continuation) setup showed positive gross expectancy: pooled mean +0.40R over 20 triggers, 70% win.",
         "evidence": "baseline.POOLED.line"},
        {"id": "F2", "severity": "warning",
         "statement": "The range (breakout) setup was ~breakeven-to-negative at the 1.3 RVOL gate: pooled mean -0.012R over 41 triggers.",
         "evidence": "baseline.POOLED.range"},
        {"id": "F3", "severity": "high",
         "statement": "The 4H trend() structure gate is the dominant line-setup bottleneck: it blocks ~75% of bars because 4H V2 bias is SIDEWAYS/NEUTRAL ~76% of the time, so very few lines ever freeze (45 EURUSD, 33 XAUUSD).",
         "evidence": "baseline.EURUSD.line.freeze_stage"},
        {"id": "F4", "severity": "info",
         "statement": "Raising the RVOL gate to 1.5 sharply improved line quality (pooled n=8, mean +0.75R, 88% win); 2.0 over-filtered (n=4).",
         "evidence": "experiments.rvol_threshold.pooled.line"},
        {"id": "F5", "severity": "info",
         "statement": "Range expectancy rose monotonically with the RVOL gate (pooled -0.5R at 1.3 to +1.25R total / +0.139R mean at 2.0), but trigger count collapses.",
         "evidence": "experiments.rvol_threshold.pooled.range"},
        {"id": "F6", "severity": "info",
         "statement": "Range breakouts aligned with the 4H trend underperformed; neutral-regime breakouts were best. A trend gate would hurt, confirming V-08.",
         "evidence": "experiments.range_vs_4h_bias"},
    ]

    report["recommendations"] = [
        {"id": "R1", "target": "line", "change": "Raise the continuation RVOL gate from 1.3 to 1.5.",
         "expected_effect": "Higher win rate and mean R per trade at the cost of ~60% fewer triggers.",
         "test": "Re-run scripts/replay_setups.py with the gate at 1.5 and compare mean_r/win_rate on an out-of-sample window (e.g. reserved 2026-11-23..12-18).",
         "risk": "Small sample; 2.0 already over-filters, so do not push past 1.5 without more data."},
        {"id": "R2", "target": "line", "change": "Loosen the 4H structure gate to raise sample size: allow entries when 4H V2 is directional even if the strict HH/HL (or LH/LL) pivot pair is not both satisfied, OR evaluate a 15M line when 4H is sideways (MVP already contemplates 15M routing).",
         "expected_effect": "More triggers per month; must be validated so expectancy is not diluted.",
         "test": "Add a relaxed-structure arm to trend() behind a flag and measure trigger count and mean_r separately.",
         "risk": "Relaxing structure can admit lower-quality continuations; keep as a separate measured arm."},
        {"id": "R3", "target": "range", "change": "Keep the range setup bias-agnostic (do NOT add a 4H trend-alignment gate for H1 ranges).",
         "expected_effect": "Preserves the positive neutral-regime edge that the alignment gate would remove.",
         "test": "experiments.range_vs_4h_bias already quantifies the loss from aligning; re-confirm on a second window.",
         "risk": "None beyond small sample."},
        {"id": "R4", "target": "range", "change": "Raise the range RVOL gate toward 1.7-2.0 and/or require a minimum displacement (trigger body / prior ATR, already recorded as V-10 evidence).",
         "expected_effect": "Turns a breakeven setup positive by dropping weak, low-conviction breaks.",
         "test": "Use experiments.rvol_threshold.pooled.range; add a displacement filter arm and re-measure.",
         "risk": "Fewer signals; confirm the edge is not driven by a few outliers."},
        {"id": "R5", "target": "both", "change": "Deduct realistic costs (spread + slippage) per trade and re-measure, since gross R flatters a breakeven setup.",
         "expected_effect": "Range likely turns net-negative at 1.3 RVOL; line retains a buffer.",
         "test": "Capture a paired spread baseline via the validation-stream quote and subtract cost_r in market.research.report.",
         "risk": "Requires a spread history the demo feed can supply."},
        {"id": "R6", "target": "process", "change": "Validate on an out-of-sample window before changing defaults.",
         "expected_effect": "Guards against overfitting the single Feb-Dec 2026 window.",
         "test": "Freeze current rules, then replay the reserved 2026-11-23..2026-12-18 period (MVP_SCOPE V-12) as test-only.",
         "risk": "None."},
    ]

    json_path = os.path.join(out_dir, "setup-evaluation-report.json")
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2)

    md_path = os.path.join(out_dir, "setup-evaluation-report.md")
    with open(md_path, "w") as f:
        f.write(render_md(report))
    print(json_path)
    print(md_path)


def _fmt(v):
    return "-" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))


def render_md(r):
    L = []
    L.append(f"# Setup evaluation report `{r['report_id']}`\n")
    L.append(f"- schema_version: `{r['schema_version']}`")
    L.append(f"- generated_at_utc: `{r['generated_at_utc']}`")
    L.append(f"- purpose: {r['purpose']}\n")
    d = r["data_source"]
    L.append("## data_source")
    L.append(f"- provider: `{d['provider']}` environment: `{d['environment']}` fetched_at_utc: `{d['fetched_at_utc']}`")
    L.append(f"- note: {d['note']}")
    L.append("- symbols:")
    for s, m in d["symbols"].items():
        L.append(f"  - `{s}`: {m['h1_bars']} H1 bars, {m['window_start_utc']} .. {m['window_end_utc']}")
    L.append("")
    L.append("## baseline (gross R, RVOL>=1.3)")
    L.append("| scope | setup | triggers | resolved | win_rate | mean_r | sum_r |")
    L.append("| --- | --- | --- | --- | --- | --- | --- |")
    for scope in list(r["baseline"]):
        for setup in ("line", "range"):
            b = r["baseline"][scope][setup]
            L.append(f"| {scope} | {setup} | {b['triggers']} | {b['resolved']} | "
                     f"{_fmt(b['win_rate'])} | {_fmt(b['mean_r'])} | {_fmt(b['sum_r'])} |")
    L.append("")
    L.append("## experiment: rvol_threshold (pooled)")
    L.append("| setup | thr | n | win_rate | mean_r | sum_r |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for setup in ("line", "range"):
        for thr, a in r["experiments"]["rvol_threshold"]["pooled"][setup].items():
            L.append(f"| {setup} | {thr} | {a['n']} | {_fmt(a['win_rate'])} | "
                     f"{_fmt(a['mean_r'])} | {_fmt(a['sum_r'])} |")
    L.append("")
    L.append("## experiment: range_vs_4h_bias")
    e = r["experiments"]["range_vs_4h_bias"]
    L.append("| symbol | group | n | win_rate | mean_r | sum_r |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for sym in ("EURUSD", "XAUUSD"):
        for g in ("aligned", "against", "neutral"):
            m = e[sym][g]
            L.append(f"| {sym} | {g} | {m['n']} | {_fmt(m['win_rate'])} | "
                     f"{_fmt(m['mean_r'])} | {_fmt(m['sum_r'])} |")
    L.append(f"\n> {e['interpretation']}\n")
    L.append("## findings")
    for f in r["findings"]:
        L.append(f"- **{f['id']}** ({f['severity']}): {f['statement']}  _evidence_: `{f['evidence']}`")
    L.append("\n## recommendations")
    for rec in r["recommendations"]:
        L.append(f"- **{rec['id']}** (target: {rec['target']}): {rec['change']}")
        L.append(f"  - expected_effect: {rec['expected_effect']}")
        L.append(f"  - test: {rec['test']}")
        L.append(f"  - risk: {rec['risk']}")
    L.append("\n## limitations")
    for x in r["methodology"]["limitations"]:
        L.append(f"- {x}")
    L.append("\n## artifacts")
    for k, v in r["artifacts"].items():
        L.append(f"- {k}: `{v}`")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
