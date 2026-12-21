"""Point-in-time checks for an operator-verified publisher calendar."""

from datetime import datetime
from pathlib import Path
import json
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from market.instruments import SYMBOLS
from market.data_validation import utc_label, utc_ms

HOUR = 3_600_000
SEOUL = ZoneInfo("Asia/Seoul")
EVENTS = {
    "FOMC_DECISION": ("federalreserve.gov", SYMBOLS),
    "FED_PRESS_CONFERENCE": ("federalreserve.gov", SYMBOLS),
    "FOMC_PROJECTIONS": ("federalreserve.gov", SYMBOLS),
    "CPI": ("bls.gov", SYMBOLS),
    "CORE_CPI": ("bls.gov", SYMBOLS),
    "NFP": ("bls.gov", SYMBOLS),
    "CORE_PCE": ("bea.gov", SYMBOLS),
    "ECB_DECISION": ("ecb.europa.eu", frozenset(("EURUSD",))),
    "MAJOR_FED_CHAIR_SPEECH": ("federalreserve.gov", SYMBOLS),
    "FOMC_MINUTES": ("federalreserve.gov", SYMBOLS),
    "GDP_ADVANCE": ("bea.gov", frozenset(("EURUSD",))),
    "INITIAL_JOBLESS_CLAIMS": ("dol.gov", SYMBOLS),
}


def publisher_url(value, domain):
    url = urlsplit(value)
    host = url.hostname or ""
    return url.scheme == "https" and (host == domain or host.endswith("." + domain))


def assess_news(snapshot, symbol, now_ms, max_age_s):
    """Keep known blocks visible even when other event families lack coverage."""
    if symbol not in SYMBOLS or type(max_age_s) is not int or max_age_s <= 0:
        raise ValueError("Expected an MVP symbol and a positive calendar age limit.")
    relevant = {kind: domain for kind, (domain, symbols) in EVENTS.items() if symbol in symbols}
    end = now_ms + 8 * HOUR
    result = dict(status="NEWS UNKNOWN", checked_at=utc_label(now_ms),
                  window_end=utc_label(end), version=None, coverage={},
                  unverified=sorted(relevant), events=[], blocking=[], release_review=[])
    if not snapshot:
        return result
    try:
        verified_at = utc_ms(snapshot["verified_at"])
        version = snapshot["version"]
        if not isinstance(version, str) or not version.strip():
            raise ValueError("Missing calendar version.")
        if not 0 <= now_ms - verified_at <= max_age_s * 1000:
            result["reason"] = "Calendar verification timestamp is stale or in the future."
            return result
        result["version"] = version
        result["verified_at"] = utc_label(verified_at)
        coverage = snapshot["coverage"]
        for kind, domain in relevant.items():
            item = coverage.get(kind)
            if (item and publisher_url(item["source"], domain)
                    and utc_ms(item["from"]) <= now_ms and utc_ms(item["until"]) >= end):
                result["coverage"][kind] = item["source"]
        unverified = set(relevant) - result["coverage"].keys()
        by_id = {}
        for event in snapshot["events"]:
            kind = event["kind"]
            if kind not in relevant:
                continue
            identifier = event["id"]
            if (not isinstance(identifier, str) or not identifier.strip()
                    or identifier in by_id or not publisher_url(event["source"], relevant[kind])):
                unverified.add(kind)
                continue
            by_id[identifier] = kind
            if event.get("status", "scheduled") == "cancelled":
                continue
            stamp = event.get("scheduled_at")
            if not stamp or event.get("status", "scheduled") != "scheduled":
                unverified.add(kind)
                continue
            release = utc_ms(stamp)
            if now_ms <= release <= end:
                row = dict(id=identifier, kind=kind, source=event["source"], version=version,
                           scheduled_utc=utc_label(release),
                           scheduled_seoul=datetime.fromisoformat(utc_label(release)).astimezone(SEOUL).isoformat(),
                           remaining_s=(release - now_ms) / 1000)
                result["events"].append(row)
                if 0 < release - now_ms <= 4 * HOUR:
                    result["blocking"].append(row)
                if release == now_ms:
                    result["release_review"].append(row)
        result["unverified"] = sorted(unverified)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        result["reason"] = "Invalid publisher calendar snapshot."
        result["unverified"] = sorted(relevant)
    result["events"].sort(key=lambda r: (r["scheduled_utc"], r["id"]))
    result["blocking"].sort(key=lambda r: (r["scheduled_utc"], r["id"]))
    if result["blocking"]:
        result["status"] = "NEWS BLOCKED"
    elif not result["unverified"]:
        result["status"] = "NEWS CLEAR"
    return result


def read_news(path):
    if path is None:
        return None
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
