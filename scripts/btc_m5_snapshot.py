"""One-shot live BTCUSD M5 snapshot via the demo cTrader validation stream.

Read-only: reads recent M5 (and H1 for context) trendbars plus the latest
spot quote, then prints a JSON summary. Does not run any setup logic, does not
touch the database. Honest feed read only.
"""

import json
import sys
from contextlib import closing
from time import time_ns

from scripts.validate_ctrader_feed import CTraderFeed, Series

SYMBOL = "BTCUSD"
DAY_MS = 86_400_000


def read_snapshot():
    now_ms = time_ns() // 1_000_000
    plans = [
        dict(symbol=SYMBOL, timeframe="M5", from_ms=now_ms - 3 * DAY_MS, count=12, quote_only=False),
        dict(symbol=SYMBOL, timeframe="H1", from_ms=now_ms - 7 * DAY_MS, count=6, quote_only=False),
    ]
    with closing(CTraderFeed("demo", [SYMBOL])) as feed:
        result = feed.read(plans)
    out = {"symbol": SYMBOL, "read_at_ms": now_ms, "series": {}}
    quote = None
    for row in result.values():
        tf = row["timeframe"]
        if row.get("error"):
            out["series"][tf] = {"error": row["error"]}
            continue
        candles = row.get("candles", [])
        out["series"][tf] = {"count": len(candles), "candles": candles}
        if row.get("quote"):
            quote = row["quote"]
    out["quote"] = quote
    return out


def main():
    print(json.dumps(read_snapshot(), indent=2))


if __name__ == "__main__":
    sys.exit(main())
