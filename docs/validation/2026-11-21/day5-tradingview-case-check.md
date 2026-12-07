# Day 5 EUR/USD case review

21 November 2026 · Seoul time

EU-03 reproduces as a strong historical example. EU-12 has a plausible 15M break in the bid archive and should go to human review because volume is unavailable. EU-13 remains a useful visual support reference, but its original entry did not reproduce on the TradingView FXCM feed.

| Case | TradingView 4H / Daily V2 | Result |
| --- | --- | --- |
| EU-03 | Bearish / bearish | The archived 1H tape reproduces the wick-low origin, a third reaction and the body break. |
| EU-12 | Bearish / neutral | The original 1H trigger fails on FXCM. A 15M body break is visible on archived prices. Human review. |
| EU-13 | Neutral / neutral | The rebound support is visible on both feeds. The original FXCM trigger is green and the 4H bias blocks an entry. |

## EU-03 · 4 October 2021 at 12:00

TradingView FXCM 4H V2 was bearish with ER20 −0.354 and ADX 47.3. The Daily classifier was also bearish. The connector could return that context but had no 2021 1H window for FXCM or OANDA, so the 1H prices below come from HistData.

- Anchor A is the rebound-origin wick at **1.15628** on the 1 October 11:00 candle. Anchor B is the later higher wick at **1.15911** on the 2 October 06:00 candle. B was confirmed at 09:00 on 4 October. The 4 October 08:00 candle supplies a third reaction with a **1.15937** wick low inside the reconstructed band.
- The trigger opened at **1.16028** and closed at **1.15975**, below the **1.15980** lower edge. Its lower wick was **3.6 pips** versus a **5.3-pip** body. Geometry passes. The archive has no usable signal volume.

## EU-12 · 7 October 2024 at 13:00

TradingView FXCM 4H V2 was bearish and Daily V2 neutral at both the earlier 15M break and the original 1H cutoff. On the 1H TradingView tape, the original 13:00 close was green, opening at **1.09710** and closing at **1.09717**. A feed-local line from the **1.09509** rebound low to the **1.09618** reopening low gives an earlier red body cross at **12:00**. The reported volume field was **7,049**, or **0.82×** the prior 20-bar median of **8,625**.

TradingView returned no 2024 15M bars for FXCM, OANDA or FOREX.COM. I aggregated the original HistData bid minutes into 15M candles and checked both the reopening low and a later fully populated higher low. [TradingView intraday history](https://www.tradingview.com/support/solutions/43000480679-historical-intraday-data-bars-and-limits-explained/), [HistData field specification](https://www.histdata.com/f-a-q/data-files-detailed-specification/).

| 15M line | Evidence at the close |
| --- | --- |
| From **1.09512** to the **1.09620** reopening low | At **08:15**, a **5.8-pip** red body closed at **1.09635**, about **0.3 pip** below the **1.09638** lower edge. The lower wick was **0.1 pip**. B was confirmed at **07:45**, but its own candle had only **11 of 15** source minutes and followed the weekend gap. |
| From **1.09512** to the later **1.09632** low | B was a fully populated candle and confirmed at **09:00**. The **10:45** candle supplied a third reaction at **1.09681**. The break closed at **13:00** at **1.09713**, about **0.7 pip** below the **1.09720** lower edge, with a **2.4-pip** body and **0.1-pip** lower wick. |

![EU-12 15M bid chart showing the rebound wick, weekend reopening low, and earlier body break](eu-12-15m.png)

**Disposition.** The more complete 15M structure supplies a clearer price pattern at the original cutoff. Both lines use bid-only data. All 774 minute-volume fields in the checked window were zero and neither historical spread nor liquidity was verified. Send the case to human review.

## EU-13 · 12 October 2024 at 06:00

- The HistData line has two clear wick anchors at **1.09000** and **1.09260**. The original red candle closed at **1.09332**, below the **1.09350** zone edge, with zero lower wick. The two anchors are the clear support reactions within the tested 0.6-pip band.
- The corresponding FXCM lows were **1.08996** and **1.09257**, each one candle earlier than the HistData anchor. The feed-local line gave a red break at **05:00**, closing at **1.09329** below the **1.09347** zone edge. Its lower wick was **0.2 pip** versus a **5.9-pip** body. The reported volume was **3,829**, or **0.58×** the prior 20-bar median of **6,596**. The **06:00** candle closed green.
- FXCM 4H V2 was **neutral** at both closes. At 06:00, ER20 was **−0.213**, short of the configured bearish threshold of **−0.30**, despite ADX **59.0** and price below a falling EMA. Keep EU-13 as a visual reference for clear support. The FXCM replay has no eligible short at either close.

### Reviewer chart follow-up

The marked 1H chart shows a healthy descending channel and rising internal support from the rebound wick low. Price breaks that inner support, then extends lower inside the broader channel. The marked 4H chart also shows a visually bearish sequence. The visible OHLC at the right edge of both charts matches the FXCM candles closing on 15 October 2024 at **18:00 Seoul time**. [Reviewer 1H chart](eu-13-reviewer-1h.png), [reviewer 4H chart](eu-13-reviewer-4h.png).

The 1H candle that appears to cross the drawn internal support closed on 12 October at **05:00 Seoul time**. The reviewer observed high volume during replay. The supplied images show price, while the FXCM connector returned **3,829** for that candle, below the **6,596** median of the preceding 20 observed 1H bars. The reviewer's volume comparison window is still open.

Rerunning the project's default V2 on up to 500 completed FXCM 4H bars returned **neutral** at the matched 1H break and at every completed 4H close through the pictured endpoint. ER20 was **−0.248** at the break and **−0.135** at the endpoint, versus the required reading below **−0.30**. Keep the healthy bearish chart label for EU-13 and record the difference from the default FXCM V2 output. The detector settings or calculation used in the reviewer replay remain unverified.

### Post-entry scenario

The follow-up markup shows the lower-high zone that would invalidate the short thesis and an illustrative bullish path. If price breaks above the defining lower high, close the short promptly and record the structural exit. Reassess for a long only when a bullish pattern or channel forms and the new setup passes the ordinary entry checks. [Reviewer trade-management chart](eu-13-reviewer-trade-management.png).

The reviewer could not verify the historical eight-hour news window for this case. Record that check as unverified. In production, use current calendar sources for the eight-hour review and enforce the four-hour pre-release restriction for listed events.

The risk budget is 1% maximum for a fully qualified entry and 0.3%–0.5% for an otherwise eligible setup with lower conviction. For a $100,000 sizing base, that is $1,000 maximum or $300–$500 at the reduced tier. Risk tiers follow setup quality and the user's comfort with the percentage. Lot size follows the selected budget and stop distance.

### Additional 1H reversal example

In the reviewer’s FXCM example, EUR/USD begins in a rising channel. The reviewer observed a high-volume line break and marked the lower-high area with a rectangle. The subsequent completed 1H body close below the latest higher low confirms the shift to bearish structure. For an existing short, price trading above the defining lower high invalidates the bearish 1H trend and triggers the manual exit. [Annotated reversal chart](1h-structure-reversal.png).

## Review conventions

The TradingView chart identified `FX:EURUSD` as FXCM. I ran the project's default V2 classifier on completed bars using the replay's fixed timeframe durations. The 1H and 15M lines use observed candle indices, so the weekend gap adds no synthetic candles. Anchor B required two completed candles on its right before use. I carried forward the original 0.5-pip half-width for EU-03 and 0.6-pip half-width for EU-12 and EU-13 as diagnostic settings. For the volume comparison I used the prior 20 observed 1H bars as a descriptive benchmark. The FXCM feed's exact volume type and an approved high-volume threshold remain open. [TradingView volume information](https://www.tradingview.com/support/solutions/43000481397-the-volume-indicator-on-my-chart-looks-odd-or-displays-zero-or-n-a-values/).

The case decisions cover chart structure, bias and trigger evidence. Invalidation, stop-loss and take-profit zones remain scheduled for a later review. [Original replay pack](../../../output/pdf/v2-historical-replay-eurusd-xauusd.pdf), [reviewer case notes](../2026-11-20/v2-case-review.md).

## Day 5 closeout

Day 5 completed. The reviewer rejected the 13 November 2025 EUR/JPY long. Its two 1H highs belonged to the same candle cluster and did not establish independent resistance reactions. Record a pass and exclude its simulated loss from V2 performance. The 6 September 2024 short remains a conditional replay (+$613.88), with full news and liquidity checks outstanding.
