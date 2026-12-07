# USD/CAD 4H sideways breakout | Sample notification and decision log

OANDA chart replay. The yellow box marks an approximate 1.42020–1.42950 range. Support was crossed to the downside. The chart shows an advance into the range, followed by a downside break. Daily bias and full V2 eligibility were unverified from the supplied snapshots.

## Sample notification 1: Support crossed

> **USD/CAD · 4H sideways range · Potential short**
>
> Price crossed support near **1.42020**. **Status: Wait.** The first bearish 4H candle closed at **1.41974**, but its lower wick was **27.8 pips** against a body of about **7.0 pips**. The candle failed the bearish wick check. Review the next completed 4H candle for this manual replay.

## Sample notification 2: Manual confirmation ready for review

> **USD/CAD · 4H bearish follow-through · Human review**
>
> The next 4H candle closed at **1.41856**, below support and below the prior close. Its bearish body was **12.0 pips**, with a **3.6-pip lower wick**. Choose **Take**, **Skip**, or **Wait**. Daily bias and the documented V2 1H trigger have not been verified for this replay.

## Decision log

| Stage | Decision or event | Evidence |
| --- | --- | --- |
| First support crossing | **Wait** | The lower wick was about four times the body. |
| Next 4H close | **Take — manual replay decision** | The bearish candle closed farther below support and passed the wick check. |
| Entry | **Short at 1.41860** | Marked entry after the confirmation close. |
| Stop-loss | **1.42672** | Marked stop above the recent rebound within the range. Initial price risk was 81.2 pips. |
| TP1 | **1.41546** | Hit. Closed 50% of the original position. |
| TP2 | **1.41082** | Hit. Closed the remaining 50%. |

**Outcome:** Both targets hit. Trader-reported result: **+0.75%**. The marked prices imply **+54.6 weighted pips**, or **about +0.67R gross**, assuming fills at the marked levels and a 50/50 split. Account risk and actual fills are needed to reconcile account return. The exact 0.5R and 1R targets from the marked entry and stop would be 1.41454 and 1.41048.

**Scope:** This is a human-reviewed 4H-to-4H training example. The documented V2 path for a range formed on 4H uses Daily and broader 4H trend alignment plus a qualifying 1H breakout close. The sample records the manual decision separately from that eligibility check.
