"""Versioned, sequential replay. Every signal remains pending human review."""

from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from uuid import uuid5, NAMESPACE_URL

from django.db import IntegrityError, transaction

from market.instruments import INSTRUMENTS
from market.bias import MarketBiasV2
from market.data_validation import MarketDataValidator, Status, utc_label, utc_ms
from market.models import ReplaySetup, Proposal, Fill
from market.scanner import REPLAY_LIMITS
from market.setup_quality import evaluate_quality
from market.setup_review import deadline_for, review_lifecycle, signal_deadline
from market.trade_risk import risk_basis
from market.volume_evidence import volume_gaps
from market.setup_rules import (
    LIMITS,
    ZONES,
    atr,
    crosses,
    line_zone,
    num,
    partition,
    RISK_BPS,
    range_zone,
    spread_gate,
    trend,
    volume,
)

VERSION = "v2-frozen/2"
LABEL = {1: "BULLISH", -1: "BEARISH"}
TF = {"M15": "15M", "H1": "1H", "H4": "4H"}


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=asdict).encode()).hexdigest()


def review_state(proposal, cutoff):
    decisions = proposal.decisions.filter(decided_at__lte=cutoff)
    decision = decisions.last()
    if not decision:
        return "REVIEW"
    fills = Fill.objects.filter(decision__in=decisions, filled_at__lte=cutoff)
    if fills.exists():
        balance = sum(f.quantity if f.leg == "ENTRY" else -f.quantity for f in fills)
        return "COOLDOWN" if balance == 0 else "MONITORING"
    return {"PASS": "COOLDOWN", "WAIT": "REVIEW", "TAKE": "MONITORING"}[decision.action]


def freeze(spec, rows, raw, signal, source):
    tf, start = spec["tf"], spec["start_ms"]
    i = [c.open_ms for c in rows[tf]].index(start)
    if spec["kind"] == "line":
        sign = {"LONG": 1, "SHORT": -1}[spec["direction"]]
        zone = line_zone(rows[tf], i, sign)
        indices = {c.open_ms: j for j, c in enumerate(rows[tf])}
        zone["confirmed_ms"] = [raw[tf]["closes"][indices[t] + 2] for t in zone["anchors"]]
    else:
        zone = range_zone(rows[tf], i, tf)
        if tf == "H4":
            approach = trend(rows[tf][:i])
            if not approach or i < 100:
                raise ValueError("WAIT: no aligned pre-range structure.")
            zone["approach"] = approach
    return dict(
        spec=spec,
        zone=zone,
        freeze_ms=signal,
        source=source,
        formation=[asdict(c) for c in rows[tf][i:]],
        inputs=raw,
    )


def evaluate(run, rows, context, spec, trigger, age, *, previous_range_state=None):
    z = run.frozen["zone"]
    bar = rows[trigger][-1]
    if spec["kind"] == "line":
        sign = z["sign"]
        center = num(z["first"]) + age * num(z["slope"])
        far = center + num(z["width"])
        context["lower"] = float(sign * center - num(z["width"]))
        context["upper"] = float(sign * center + num(z["width"]))
        if sign * num(bar.close) <= far:
            return 0, "WAIT"
        run.state = "INVALID"
        if not crosses(bar, sign, center - num(z["width"]), far):
            return 0, "failed first break"
        structure = trend(rows["H4"])
        context["structure"] = structure
        if not structure or structure["sign"] != sign or context["D1"] == LABEL[-sign]:
            return 0, "WAIT_STRUCTURE_CONFLICT"
        rv = volume(rows[trigger], spec["session"])
        context["volume"] = rv
        if not rv["passes"]["1.3"]:
            return 0, "low volume"
        return sign, "trigger"

    lo, hi = num(z["low"]), num(z["high"])
    if age > LIMITS[spec["tf"]][1]:
        run.state = "EXPIRED"
        return 0, "expired"
    if "approach" in z:
        prior = z["approach"]
        sign = prior["sign"]
        if any(
            sign * (num(c.close) - num(prior["protected"])) < 0
            for c in rows["H4"]
            if c.open_ms >= spec["start_ms"]
        ):
            run.state = "INVALID"
            return 0, "protected swing broken"
    if run.proposal_id:
        state = previous_range_state or review_state(run.proposal, datetime.fromisoformat(utc_label(bar.open_ms)))
        if state != "COOLDOWN":
            run.state, run.inside = state, 0
            return 0, state
        if run.state != "ARMED":
            run.state = state
            run.inside = run.inside + 1 if lo < num(bar.close) < hi else 0
            if run.inside >= 2:
                run.state = "ARMED"
            return 0, run.state
    for sign, edge in ((1, hi), (-1, -lo)):
        if crosses(bar, sign, edge, edge):
            if "approach" in z and (sign != prior["sign"] or context["D1"] != LABEL[sign]):
                return 0, "WAIT_STRUCTURE_CONFLICT"
            return sign, "trigger"
    return 0, "WAIT"


@transaction.atomic
def step(*, symbol, feed, calendar, clock, quote, candles, spec, action, spreads=()):
    tf, kind = spec["tf"], spec["kind"]
    if (
        tf not in LIMITS
        or kind not in ("line", "range")
        or (kind == "line" and tf != "H1")
        or spec["session"] not in ZONES
        or symbol not in INSTRUMENTS
        or not feed.strip()
        or action not in ("freeze", "scan", "invalidate")
        or clock.synchronized is not True
        or quote.source_ms > clock.now_ms
    ):
        raise ValueError("Invalid replay configuration or cutoff.")
    trigger = "H1" if tf == "H4" else tf
    required = kind == "line" or tf == "H4"
    counts = {
        "M5": 1,
        trigger: 720 if kind == "line" else 100,
        "H4": 130 if tf == "H4" else 100,
        "D1": 100,
    }
    gate = MarketDataValidator({symbol: calendar}, thresholds=REPLAY_LIMITS)
    rows, raw, context = {}, {}, {}
    for interval, count in counts.items():
        supplied = candles.get(interval, ())
        check = gate.validate(
            symbol, interval, clock=clock, candles=supplied, quote=quote, lookback=count,
            context_only=interval in ("H4", "D1") and spec["phase"] != "test",
        )
        slots = calendar.closed_slots(interval, clock.now_ms, count) if interval in calendar.alignment_seconds else ()
        if not check.valid and check.status != Status.STALE_QUOTE:
            if interval in ("D1", "H4"):
                gap = volume_gaps(feed.strip(), symbol, interval, slots, supplied,
                                  cutoff_ms=clock.now_ms, required=required)
                if not required:
                    context[interval] = "INCOMPLETE/" + check.status.value
                    if gap:
                        context.setdefault("volume_evidence", []).append(gap)
                    continue
                if gap:
                    raise ValueError(f"{interval} {check.status}: {check.reason} " + json.dumps(gap))
            raise ValueError(f"{interval} {check.status}: {check.reason}")
        if interval == trigger:
            signal = check.expected.close_ms
        if interval in ("H4", "D1"):
            if check.expected.close_ms > signal:
                raise ValueError("Future context.")
            context[interval] = MarketBiasV2().classify(check.candles[-100:])["bias_v2"]
        rows[interval] = check.candles
        raw[interval] = dict(
            status=check.status.value,
            candles=[asdict(c) for c in check.candles],
            closes=[s.close_ms for s in slots],
        )
    context["stale_quote"] = any(s["status"] == "STALE_QUOTE" for s in raw.values())
    if spec["phase"] == "test" and spec.get("reviewed") is not False:
        raise ValueError("Only unreviewed snapshots may enter the test partition.")
    split = partition(spec["start_ms"], signal, spec["plan"])
    if split != spec["phase"]:
        raise ValueError("Incorrect evaluation partition.")
    source = dict(feed=feed.strip(), symbol=symbol, version=VERSION)
    return advance(source=source, spec=spec, rows=rows, raw=raw, context=context,
                   signal=signal, calendar=calendar, clock=clock, quote=quote,
                   spreads=spreads, action=action, split=split)


def advance(*, source, spec, rows, raw, context, signal, calendar, clock, quote,
            spreads, action, split):
    """Advance one validated close inside the caller's atomic transaction."""
    tf, kind = spec["tf"], spec["kind"]
    trigger = "H1" if tf == "H4" else tf
    symbol = source["symbol"]
    key = uuid5(NAMESPACE_URL, digest([source, kind, tf, spec["start_ms"]]))
    bar = rows[trigger][-1]
    if action == "freeze":
        frozen = freeze(spec, rows, raw, signal, source)
        active = digest([source, tf]) if kind == "range" else None
        try:
            run, created = ReplaySetup.objects.get_or_create(
                pk=key, defaults=dict(frozen=frozen, last_ms=signal, active_range=active)
            )
        except IntegrityError as exc:
            raise ValueError("Finish the active range before freezing another.") from exc
        if digest(run.frozen) != digest(frozen):
            raise ValueError("Existing freeze cannot be redrawn.")
        return dict(setup_id=str(key), status="frozen" if created else "existing")
    run = ReplaySetup.objects.select_for_update().filter(pk=key).first()
    if not run or spec != run.frozen["spec"]:
        raise ValueError("Missing or changed freeze.")
    fingerprint = digest([raw, action, context, quote, spreads])
    if signal == run.last_ms and run.last_result.get("digest") == fingerprint:
        return run.last_result
    slots = calendar.closed_slots(trigger, clock.now_ms, 2)
    if len(slots) != 2 or slots[0].close_ms != run.last_ms:
        raise ValueError("Advance one completed trigger at a time.")
    if run.state in ("INVALID", "EXPIRED", "CONSUMED"):
        raise ValueError("Closed setup.")
    previous_range_state = None
    if run.active_range and run.proposal_id:
        if split == "test":
            previous_range_state = review_state(run.proposal, datetime.fromisoformat(utc_label(bar.open_ms)))
        else:
            proposal = run.proposal
            cutoff = datetime.fromisoformat(utc_label(signal))
            deadline = deadline_for(proposal) or signal_deadline(
                calendar, trigger, utc_ms(proposal.proposed_at.isoformat())
            )
            previous = review_lifecycle(proposal, now=cutoff, deadline=deadline)
            context["previous_review"] = dict(previous, proposal_id=str(proposal.pk))
            fills = list(Fill.objects.filter(decision__proposal=proposal, filled_at__lte=cutoff))
            if fills:
                balance = sum(f.quantity if f.leg == Fill.Leg.ENTRY else -f.quantity for f in fills)
                previous_range_state = "COOLDOWN" if balance == 0 else "MONITORING"
            elif previous["state"] in ("DISQUALIFIED", "EXPIRED"):
                previous_range_state = "COOLDOWN"
            else:
                previous_range_state = "REVIEW"
    if previous_range_state == "MONITORING":
        run.state = "MONITORING"
        sign, reason = 0, "MONITORING"
    elif action == "invalidate":
        run.state = "INVALID"
        sign, reason = 0, "reviewer invalidation"
    else:
        start = spec["start_ms"]
        formation = run.frozen["formation"]
        existing = [asdict(c) for c in rows[tf] if c.open_ms >= start]
        fields = ("open_ms", "open", "high", "low", "close", "tick_volume")
        if len(existing) < len(formation) or any(
            a[k] != b[k] for a, b in zip(existing, formation) for k in fields
        ):
            raise ValueError("Revised or unavailable formation.")
        # Reject revisions to pre-freeze baselines, including the pre-range trend.
        for interval, block in run.frozen["inputs"].items():
            if interval == "M5" or interval not in raw:
                continue
            original = {c["open_ms"]: c for c in block["candles"]}
            if any(
                any(c[k] != original[c["open_ms"]][k] for k in fields)
                for c in raw[interval]["candles"]
                if c["open_ms"] in original
            ):
                raise ValueError("Revised historical " + interval)
        age = sum(c.open_ms < bar.open_ms for c in rows[tf] if c.open_ms >= start)
        sign, reason = evaluate(run, rows, context, spec, trigger, age, previous_range_state=previous_range_state)
    result = dict(
        setup_id=str(key), signal_ms=signal, status=reason, digest=fingerprint, context=context
    )
    if sign:
        run.attempts += 1
        run.inside = 0
        needs_review = True
        # The frozen holdout evaluates the original technical candidates.
        if split != "test":
            quality = evaluate_quality(frozen=run.frozen, rows=rows, context=context, trigger=trigger,
                                       sign=sign, signal_ms=signal)
            result["setup_quality"] = quality
            needs_review = quality["review_required"]
            if not needs_review:
                result["status"] = "recorded without review"
            else:
                deadline = signal_deadline(calendar, trigger, signal)
                result["review_deadline_utc"] = deadline.isoformat() if deadline else None
        run.state = "CONSUMED" if kind == "line" else "REVIEW" if needs_review else "ARMED"
        prior_atr = atr(rows[trigger][:-1])
        if prior_atr <= 0:
            raise ValueError("Zero ATR.")
        attempt = uuid5(key, str(run.attempts))
        if kind == "range":
            result["range_id"] = str(key)
        result.update(
            attempt_id=str(attempt),
            spread=spread_gate(quote, spreads, spec["session"], clock.now_ms),
            displacement=float(abs(num(bar.close) - num(bar.open)) / prior_atr),
            risk_basis=risk_basis(rows[trigger], timeframe=trigger, direction="LONG" if sign == 1 else "SHORT",
                                  signal_ms=signal, closes=raw[trigger]["closes"]),
        )
        proposal = Proposal.objects.create(
            id=attempt,
            instrument=INSTRUMENTS[symbol],
            rule_version=source["version"],
            risk=dict(balance_risk_bps=RISK_BPS[trigger], target_r=1 if kind == "range" else 2),
            setup_timeframe=TF[tf],
            trigger_timeframe=TF[trigger],
            proposed_at=datetime.fromisoformat(utc_label(signal)),
            entry_price=Decimal(str(bar.close)),
            direction="LONG" if sign == 1 else "SHORT",
            confirmation_status=Proposal.Confirmation.PENDING if needs_review else Proposal.Confirmation.UNCONFIRMED,
            evidence=dict(
                **result,
                mode="demo" if split == "demo" else "replay",
                source=source,
                spec=spec,
                zone=run.frozen["zone"],
                freeze_ms=run.frozen["freeze_ms"],
                series=raw,
                quote=asdict(quote),
                clock=asdict(clock),
                trigger=asdict(bar),
                entry_authorized=False,
            ),
        )
        if needs_review:
            run.proposal = proposal
    if run.state in ("INVALID", "EXPIRED"):
        run.active_range = None
    run.last_ms, run.last_result = signal, result
    run.save()
    return result
