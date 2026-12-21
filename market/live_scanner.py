"""Read-only candidate creation for one reviewer-frozen H1 continuation setup."""

from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from django.db import transaction

from market.instruments import INSTRUMENTS
from market.bias import MarketBiasV2
from market.data_validation import DEFAULTS, MarketDataValidator, Status, utc_label
from market.models import Proposal, ReplaySetup
from market.replay import digest, evaluate, freeze
from market.setup_notifications import schedule
from market.setup_quality import evaluate_quality
from market.setup_review import signal_deadline
from market.setup_rules import RISK_BPS, ZONES, num
from market.trade_risk import proposal_basis, risk_basis
from market.volume_evidence import volume_gaps

RULE_VERSION = "v2-h1-continuation/live-1"
LOOKBACKS = {"H1": 720, "M5": 1, "H4": 100, "D1": 100}
SERIES_FIELDS = ("open_ms", "open", "high", "low", "close", "tick_volume")


def snapshot(symbol, feed, calendar, clock, quote, candles, limits):
    gate = MarketDataValidator({symbol: calendar}, thresholds=limits)
    rows, raw, context, failures, gaps = {}, {}, {}, {}, []
    for timeframe, count in LOOKBACKS.items():
        bars = candles.get(timeframe, ())
        check = gate.validate(symbol, timeframe, clock=clock, quote=quote,
                              candles=bars, lookback=count, context_only=timeframe in ("H4", "D1"))
        slots = calendar.closed_slots(timeframe, clock.now_ms, count)
        if timeframe in ("H4", "D1"):
            gap = volume_gaps(feed, symbol, timeframe, slots, bars, cutoff_ms=clock.now_ms,
                              required=True)
            if gap:
                gaps.append(gap)
        if check.status not in (Status.VALID, Status.STALE_QUOTE):
            failures[timeframe] = dict(status=check.status.value, reason=check.reason,
                                       missing_opens=[utc_label(ms) for ms in check.missing_opens])
            continue
        rows[timeframe] = check.candles
        raw[timeframe] = dict(status=check.status.value,
                              candles=[asdict(candle) for candle in check.candles],
                              closes=[slot.close_ms for slot in slots])
    signal = raw["H1"]["closes"][-1] if "H1" in raw else None
    if not failures:
        for timeframe in ("H4", "D1"):
            if raw[timeframe]["closes"][-1] > signal:
                failures[timeframe] = dict(status="FUTURE_CONTEXT")
                continue
            context[timeframe] = MarketBiasV2().classify(rows[timeframe])["bias_v2"]
    context["stale_quote"] = any(row["status"] == Status.STALE_QUOTE for row in raw.values())
    return signal, rows, raw, context, failures, gaps


def series_changes(frozen, current):
    for timeframe, original in frozen["inputs"].items():
        if timeframe == "M5":
            continue
        prior = {bar["open_ms"]: tuple(bar[key] for key in SERIES_FIELDS) for bar in original["candles"]}
        for bar in current[timeframe]["candles"]:
            stamp = bar["open_ms"]
            if stamp in prior and tuple(bar[key] for key in SERIES_FIELDS) != prior[stamp]:
                return timeframe
    return None


@transaction.atomic
def process(*, symbol, feed, calendar, clock, quote, candles, context_limits,
            direction, origin_ms, session, action, news, connected=True):
    if (symbol not in INSTRUMENTS or not feed.strip()
            or direction not in ("LONG", "SHORT") or session not in ZONES
            or set(context_limits) != {"H4", "D1"} or action not in ("freeze", "scan")):
        raise ValueError("Invalid live H1 scanner configuration.")
    source = dict(feed=feed, symbol=symbol, version=RULE_VERSION)
    spec = dict(tf="H1", kind="line", direction=direction, start_ms=origin_ms, session=session)
    key = uuid5(NAMESPACE_URL, digest([source, spec]))
    base = dict(setup_id=str(key), evaluated_utc=utc_label(clock.now_ms), entry_authorized=False)
    if not connected:
        return dict(base, status="FEED_UNAVAILABLE")
    signal, rows, raw, context, failures, gaps = snapshot(
        symbol, feed, calendar, clock, quote, candles, dict(DEFAULTS, **context_limits)
    )
    if failures:
        return dict(base, status="DATA_BLOCKED", failures=failures, volume_evidence=gaps)
    if action == "freeze":
        frozen = freeze(spec, rows, raw, signal, source)
        run, created = ReplaySetup.objects.get_or_create(pk=key, defaults={
            "last_ms": signal, "frozen": frozen,
        })
        return dict(base, status="frozen" if created else "existing freeze",
                    freeze_ms=run.frozen["freeze_ms"])

    run = ReplaySetup.objects.select_for_update().filter(pk=key).first()
    if run is None:
        return dict(base, status="FREEZE_REQUIRED")
    if signal == run.last_ms and run.last_result:
        result = dict(run.last_result, current_context=context, current_news=news)
        if "candidate_id" in result and result["status"] == "pending review":
            result["status"] = "existing candidate"
        return result
    if run.state != "ARMED":
        return dict(base, status=run.state)
    if signal <= run.last_ms:
        return dict(base, status="WAIT_NEXT_CLOSE")
    changed = series_changes(run.frozen, raw)
    if changed:
        return dict(base, status="REVISED_HISTORY", timeframe=changed)

    closes = raw["H1"]["closes"]
    bars = rows["H1"]
    formation_open = run.frozen["formation"][0]["open_ms"]
    if run.last_ms not in closes or not any(bar.open_ms == formation_open for bar in bars):
        return dict(base, status="HISTORY_GAP", last_processed_utc=utc_label(run.last_ms))
    # Retire after a missed outside close. Only the latest closed candle can
    # create a currently reviewable candidate.
    zone = run.frozen["zone"]
    start = next(index for index, bar in enumerate(bars) if bar.open_ms == formation_open)
    past = closes.index(run.last_ms) + 1
    for index in range(past, len(bars) - 1):
        far = num(zone["first"]) + (index - start) * num(zone["slope"]) + num(zone["width"])
        if zone["sign"] * num(bars[index].close) > far:
            run.state = "INVALID"
            run.last_ms = signal
            run.last_result = dict(base, status="MISSED_FIRST_BREAK", break_utc=utc_label(closes[index]))
            run.save(update_fields=("state", "last_ms", "last_result"))
            return run.last_result
    context["news"] = news
    result = dict(base, signal_utc=utc_label(signal), context=context)
    try:
        sign, reason = evaluate(run, rows, context, spec, "H1", len(bars) - 1 - start)
    except ValueError as exc:
        sign, reason = 0, str(exc)
    result["status"] = reason
    if sign:
        candidate_id = uuid5(NAMESPACE_URL, digest([source, "H1", signal, direction]))
        quality = evaluate_quality(frozen=run.frozen, rows=rows, context=context, trigger="H1",
                                   sign=sign, signal_ms=signal)
        needs_review = quality["review_required"]
        result.update(candidate_id=str(candidate_id), status="pending review" if needs_review else "recorded without review",
                      setup_quality=quality)
        deadline = signal_deadline(calendar, "H1", signal) if needs_review else None
        result["review_deadline_utc"] = deadline.isoformat() if deadline else None
        basis = risk_basis(bars, timeframe="H1", direction=direction, signal_ms=signal, closes=closes)
        proposal, created = Proposal.objects.get_or_create(pk=candidate_id, defaults={
            "instrument": INSTRUMENTS[symbol], "setup_timeframe": "1H",
            "trigger_timeframe": "1H", "direction": direction,
            "rule_version": RULE_VERSION,
            "confirmation_status": Proposal.Confirmation.PENDING if needs_review else Proposal.Confirmation.UNCONFIRMED,
            "proposed_at": datetime.fromisoformat(result["signal_utc"]),
            "entry_price": Decimal(str(bars[-1].close)),
            "risk": dict(balance_risk_bps=RISK_BPS["H1"], target_r=2),
            "evidence": dict(result, source=source, spec=spec, trigger=asdict(bars[-1]), risk_basis=basis,
                             zone=zone, freeze_ms=run.frozen["freeze_ms"],
                             quote=asdict(quote), clock=asdict(clock), series=raw),
        })
        run.proposal = proposal
        run.state = "CONSUMED"
        if created and needs_review:
            expires = schedule(proposal, calendar, "H1")
            result["notification_schedule"] = (
                dict(status="SCHEDULED", expires_utc=expires.isoformat()) if expires
                else dict(status="CALENDAR_COVERAGE_MISSING")
            )
        if not created:
            result.update(status="existing candidate", setup_id=proposal.evidence["setup_id"],
                          context=proposal.evidence["context"], current_context=context, current_news=news,
                          setup_quality=proposal.evidence.get("setup_quality"),
                          review_deadline_utc=proposal.evidence.get("review_deadline_utc"))
        result["risk_basis"] = proposal_basis(proposal)
    run.last_ms, run.last_result = signal, result
    run.save(update_fields=("state", "last_ms", "last_result", "proposal"))
    return result
