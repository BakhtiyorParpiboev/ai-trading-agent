"""Review evidence for higher-timeframe volume that failed the data gate."""

from market.data_validation import utc_label


def volume_gaps(feed, symbol, timeframe, slots, candles, *, cutoff_ms, required):
    expected = {slot.open_ms: slot for slot in slots}
    issues = []
    for candle in candles:
        if any(type(stamp) is not int for stamp in (candle.open_ms, candle.requested_ms, candle.received_ms)):
            continue
        slot = expected.get(candle.open_ms)
        if not slot or not slot.close_ms <= candle.requested_ms <= candle.received_ms <= cutoff_ms:
            continue
        volume = candle.tick_volume
        if type(volume) is int and volume > 0:
            continue
        reason = "MISSING_TICK_VOLUME" if volume is None else "INVALID_TICK_VOLUME"
        item = {
            "open_utc": utc_label(slot.open_ms),
            "close_utc": utc_label(slot.close_ms),
            "reason": reason,
            "reported_value": volume if type(volume) is int else None,
        }
        if item not in issues:
            issues.append(item)
    if not issues:
        return None
    return {
        "status": "VOLUME UNVERIFIED",
        "feed": feed,
        "symbol": symbol,
        "timeframe": timeframe,
        "field": "tick_volume",
        "volume_type": "provider tick activity",
        "required": required,
        "evaluated_utc": utc_label(cutoff_ms),
        "candles": sorted(issues, key=lambda row: (row["open_utc"], row["reason"])),
        "review_action": "Verify volume on the same feed and re-run the data check.",
    }
