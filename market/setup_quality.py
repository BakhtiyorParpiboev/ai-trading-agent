"""Approved FQ-V2-05 technical setup rubric."""

from market.data_validation import utc_label
from market.setup_rules import num, trend

VERSION = "setup-quality/1"
REVIEW_THRESHOLD = 70
BIAS = {1: "BULLISH", -1: "BEARISH"}


def review_required(percentage):
    return percentage is not None and percentage > REVIEW_THRESHOLD


def item(name, points, maximum, reason, **evidence):
    return dict(criterion=name, points=points, maximum=maximum,
                deduction=maximum - points, reason=reason, evidence=evidence)


def line_reactions(frozen, sign):
    zone = frozen["zone"]
    formation = frozen["formation"]
    indices = {row["open_ms"]: i for i, row in enumerate(formation)}
    first, last = (indices[stamp] for stamp in zone["anchors"])
    slope, width, origin = (num(zone[name]) for name in ("slope", "width", "first"))

    def departed(left, right):
        return any(sign * num(formation[i]["close"]) < origin + (i - first) * slope - width
                   for i in range(left + 1, right))

    if not departed(first, last):
        return None
    extras = []
    for stamp in zone["extra"]:
        i = indices[stamp]
        if departed(last, i):
            extras.append(stamp)
            last = i
    return extras


def evaluate_quality(*, frozen, rows, context, trigger, sign, signal_ms):
    """Score an already-qualified trigger using its frozen and validated evidence."""
    zone, spec = frozen["zone"], frozen["spec"]
    timeframe = spec["tf"]
    is_line = spec["kind"] == "line"
    is_h4_range = not is_line and timeframe == "H4"
    bar = rows[trigger][-1]
    local_range = not is_line and not is_h4_range
    near = context["lower" if sign == 1 else "upper"] if is_line else zone["high" if sign == 1 else "low"]
    far = context["upper" if sign == 1 else "lower"] if is_line else near
    wick = num(bar.high) - num(bar.close) if sign == 1 else num(bar.close) - num(bar.low)
    points = [
        item("directional_body", 25 if local_range else 20, 25 if local_range else 20,
             "The completed directional candle crossed the frozen boundary and closed beyond it.",
             timeframe=trigger, candle_open_utc=utc_label(bar.open_ms), open=str(bar.open),
             close=str(bar.close), near_edge=str(near), far_edge=str(far)),
        item("directional_wick", 10, 10, "The directional wick is no longer than the body.",
             timeframe=trigger, wick=str(float(wick)), body=str(float(abs(num(bar.close) - num(bar.open))))),
    ]
    missing, flags = [], []
    base = dict(version=VERSION, signal_utc=utc_label(signal_ms), threshold_percent=REVIEW_THRESHOLD,
                setup="continuation" if is_line else "sideways_h4" if is_h4_range else "sideways_local",
                criteria=points, missing_evidence=missing, flags=flags)
    if is_line:
        more = line_reactions(frozen, sign)
        if more is None:
            missing.append(dict(timeframe=timeframe, code="INDEPENDENT_LINE_REACTIONS_UNVERIFIED",
                                detail="No completed close moved away from the line band between its anchors."))
            return dict(base, status="UNVERIFIED", percent=None, review_required=False)
        reason = ("At least three independent reactions were confirmed before the trigger."
                  if more else "Two independent reactions were confirmed. A third was unconfirmed.")
        points.append(item("frozen_line", 30 if more else 20, 30, reason, timeframe=timeframe,
                           anchors_utc=[utc_label(ms) for ms in zone["anchors"]],
                           anchors_confirmed_utc=[utc_label(ms) for ms in zone["confirmed_ms"]],
                           extra_reactions_utc=[utc_label(ms) for ms in more]))
    else:
        points.extend((
            item("frozen_range", 20 if local_range else 10, 20 if local_range else 10,
                 "The frozen boundaries and formation length passed validation.",
                 timeframe=timeframe, low=zone["low"], high=zone["high"], frozen_utc=utc_label(frozen["freeze_ms"]),
                 formation_candles=len(frozen["formation"])),
            item("range_reactions", 25 if local_range else 15, 25 if local_range else 15,
                 "Both range edges have at least two independent reactions.", timeframe=timeframe),
        ))
        for side in ("support", "resistance"):
            hits = zone[side]
            third = len(hits) >= 3
            reason = f"A third reaction at {side} was confirmed." if third else f"A third reaction at {side} was unconfirmed."
            points.append(item(f"{side}_reaction_bonus", 10 if third else 0, 10, reason, timeframe=timeframe,
                               reactions_utc=[utc_label(ms) for ms in hits]))
    if local_range:
        for tf in ("H4", "D1"):
            bias = context.get(tf)
            if not bias or bias.startswith("INCOMPLETE/"):
                missing.append(dict(timeframe=tf, code="OPTIONAL_CONTEXT_INCOMPLETE", detail=bias))
            elif bias == BIAS[-sign]:
                flags.append(dict(timeframe=tf, code="OPPOSING_OPTIONAL_BIAS", detail=bias))
        missing.extend(context.get("volume_evidence", ()))
    else:
        structure = context["structure"] if is_line else zone["approach"]
        points.append(item("h4_trend", 15, 15, "The applicable H4 trend and protected swing passed.",
                           timeframe="H4", structure=structure))
        daily = context["D1"]
        if is_line:
            daily_structure = trend(rows["D1"])
            aligned = daily == BIAS[sign] and daily_structure is not None and daily_structure["sign"] == sign
            if aligned:
                detail = "Daily bias and confirmed swing structure support the trade."
            elif daily in ("NEUTRAL", "SIDEWAYS"):
                detail = "Daily is neutral or sideways. Directional agreement earned partial points."
                if daily == "NEUTRAL":
                    flags.append(dict(timeframe="D1", code="DAILY_BIAS_AMBIGUOUS", detail=daily))
            else:
                detail = "Daily bias agrees. Directional swing structure needs human confirmation."
                missing.append(dict(timeframe="D1", code="DAILY_STRUCTURE_UNVERIFIED", detail=detail))
            points.append(item("daily_context", 10 if aligned else 5, 10, detail, timeframe="D1", bias=daily,
                               structure=daily_structure))
            volume = context["volume"]
            full = volume["passes"]["1.5"]
            reason = "Relative volume meets 1.50×." if full else "Relative volume meets 1.30× and falls below 1.50×."
            points.append(item("trigger_relative_volume", 15 if full else 8, 15, reason,
                               timeframe=trigger, **volume))
            if volume["exceptional"]:
                flags.append(dict(timeframe=trigger, code="REVIEW_NEWS_AND_SPREAD", detail="RVOL is at least 2.00×."))
        else:
            points.append(item("daily_context", 10, 10, "Daily V2 agrees with the H4 trend and breakout.",
                               timeframe="D1", bias=daily))
    percentage = sum(row["points"] for row in points)
    return dict(base, status="SCORED", percent=percentage, review_required=review_required(percentage))
