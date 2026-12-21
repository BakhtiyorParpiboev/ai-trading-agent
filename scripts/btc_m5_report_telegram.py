"""Read a live BTCUSD M5 snapshot from demo cTrader and report an honest status
to Telegram. This is NOT a trade signal: the two project setups only support
H1 triggers, so no setup is evaluated for BTC/M5. The message reports
the live feed state plus a descriptive view of recent M5 bars.
"""

from datetime import datetime, timezone

from market.telegram_notify import send_message
from scripts.btc_m5_snapshot import read_snapshot


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def describe(snap):
    m5 = snap["series"].get("M5", {})
    h1 = snap["series"].get("H1", {})
    quote = snap.get("quote")
    lines = [
        "📟 BTCUSD — jonli feed holati (demo cTrader, M5)",
        "",
        f"O'qilgan vaqt: {utc(snap['read_at_ms'])}",
    ]

    if m5.get("error") or not m5.get("candles"):
        lines.append(f"M5: ❌ ma'lumot yo'q ({m5.get('error', 'bo‘sh')})")
        bars = []
    else:
        bars = m5["candles"]
        last = bars[-1]
        direction = "bearish 🔻" if last["close"] < last["open"] else "bullish 🔺" if last["close"] > last["open"] else "doji ▪️"
        closes = [b["close"] for b in bars]
        lo = min(b["low"] for b in bars)
        hi = max(b["high"] for b in bars)
        trend_closes = " → ".join(f"{c:,.0f}" for c in closes[-5:])
        lines += [
            f"M5 barlar: {m5['count']} ta (oxirgi yopilgan)",
            f"Oxirgi M5 bar ochilish: {utc(last['open_ms'])}",
            f"  O {last['open']:,.2f}  H {last['high']:,.2f}  L {last['low']:,.2f}  C {last['close']:,.2f}",
            f"  Yopilish yo'nalishi: {direction}  (vol {last['tick_volume']})",
            f"  So'nggi 5 M5 yopilish: {trend_closes}",
            f"  11-bar oralig'i: {lo:,.0f} – {hi:,.0f}",
        ]

    if h1.get("candles"):
        h1_last = h1["candles"][-1]
        lines.append(f"H1 kontekst (oxirgi yopilgan close): {h1_last['close']:,.2f} @ {utc(h1_last['open_ms'])}")

    if quote:
        spread = quote["ask"] - quote["bid"]
        lines += [
            "",
            f"Jonli kotirovka: bid {quote['bid']:,.2f} / ask {quote['ask']:,.2f}  (spread {spread:,.2f})",
            f"Kotirovka vaqti: {utc(quote['source_ms'])}",
        ]
    else:
        lines.append("Jonli kotirovka: ❌ olinmadi")

    lines += [
        "",
        "⚠️ MUHIM — bu SIGNAL EMAS.",
        "Loyihadagi ikkala setup (H1 line-zone va H1 continuation) faqat "
        "H1 triggerni qo'llab-quvvatlaydi. BTC/M5 uchun "
        "avtomatik setup mantiqi mavjud emas, shuning uchun tahlil o'tkazilmadi.",
        "Yuqoridagilar faqat jonli feed holati va so'nggi M5 barlarning tavsifi.",
    ]
    return "\n".join(lines)


def main():
    snap = read_snapshot()
    text = describe(snap)
    result = send_message(text)
    print(f"Telegram delivered: message_id={result.get('message_id')} chat={result.get('chat', {}).get('id')}")


if __name__ == "__main__":
    main()
