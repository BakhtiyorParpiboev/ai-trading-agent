"""Discover intact H1 lines only after validating the complete demo snapshot."""
from django.db import transaction

from market.data_validation import DEFAULTS, utc_label
from market.live_scanner import RULE_VERSION, process, snapshot
from market.models import ReplaySetup
from market.setup_rules import line_zone, pivots


@transaction.atomic
def discover(**inputs):
    base = dict(symbol=inputs["symbol"], entry_authorized=False)
    if not inputs["connected"]:
        return dict(base, status="FEED_UNAVAILABLE")
    signal, rows, _, _, failures, gaps = snapshot(
        inputs["symbol"], inputs["feed"], inputs["calendar"], inputs["clock"],
        inputs["quote"], inputs["candles"], dict(DEFAULTS, **inputs["context_limits"]))
    if failures:
        return dict(base, status="DATA_BLOCKED", failures=failures, volume_evidence=gaps)

    bars = rows["H1"]
    results = []
    runs = ReplaySetup.objects.filter(
        frozen__source__feed=inputs["feed"], frozen__source__symbol=inputs["symbol"],
        frozen__source__version=RULE_VERSION, frozen__spec__session=inputs["session"],
        frozen__spec__start_ms__gte=bars[0].open_ms,
    )
    seen = set()
    for state, spec in runs.order_by("pk").values_list("state", "frozen__spec"):
        direction, origin = spec["direction"], spec["start_ms"]
        seen.add((direction, origin))
        if state == "ARMED":
            result = process(**inputs, direction=direction, origin_ms=origin, action="scan")
            results.append(dict(direction=direction, **result))

    # Select the latest intact origin per direction, keeping prior lines frozen.
    # Never fit a new line and trigger it on the same close.
    for direction, sign in (("LONG", 1), ("SHORT", -1)):
        for index, _ in reversed(pivots(bars[-100:], sign)):
            index += len(bars) - 100
            origin = bars[index].open_ms
            try:
                line_zone(bars, index, sign)
            except ValueError:
                continue
            if (direction, origin) not in seen:
                result = process(**inputs, direction=direction, origin_ms=origin, action="freeze")
                results.append(dict(direction=direction, origin=utc_label(origin), **result))
            break
    return dict(base, status="SCANNED", close=utc_label(signal), results=results)
