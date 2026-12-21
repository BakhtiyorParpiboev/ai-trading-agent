# FQ-03 Spotware demo calendar audit

## Sessions and holidays

On December 18, 2026 the view-only cTrader Open API request returned five weekly sessions per symbol for the Spotware demo account. Both symbols had zero holiday entries returned. `ProtoOASymbolByIdReq` supplies current symbol metadata. The response does not specify when each regular schedule first took effect or attest to holiday coverage for a historical period. [Captured metadata](fq-03-spotware-demo-schedule.json) · [cTrader message schema](https://help.ctrader.com/open-api/messages/#protooasymbolbyidreq) · [Schedule and holiday fields](https://help.ctrader.com/open-api/model-messages/#protooasymbol)

| Symbol | API timezone | Daily sessions |
| --- | --- | --- |
| EURUSD | America/New_York | Open Sunday through Thursday at 17:00:05 local time. Each session ends the next day at 16:29:55. |
| XAUUSD | UTC | Open Sunday through Thursday at 23:01 UTC. Each session ends the next day at 21:59 UTC, with Friday ending at 21:57 UTC. |

```sh
node scripts/ctrader_feed.mjs --demo --symbol-schedule
```

## Historical H1 comparison

Compare the returned weekly intervals, expanded in the API timezone, with candle opens in the archived December 16 capture. An H1 slot is expected if it overlaps any part of a session, including a partial opening or closing hour. Compare within each symbol's observed history through October 30. The source is `/tmp/history.json`, SHA-256 `b7543f1869f029ae34948bd7df18ec119fea83638876065a8fd74e5cb2d86454`. Validation, quarantine and unseen windows were excluded. The archive does not record a broker title. A fresh Spotware demo request corroborated the six XAUUSD windows below by matching all 345 H1 opens exactly.

| Symbol and schedule | Observed H1 opens | Expected H1 slots | Expected but absent | Observed outside candidate sessions |
| --- | ---: | ---: | ---: | ---: |
| EURUSD, API schedule | 4,211 | 4,211 | 0 | 0 |
| XAUUSD, API schedule as fixed UTC | 4,251 | 4,292 | 198 | 157 |
| XAUUSD, exploratory New York seasonal shift of winter hours | 4,251 | 4,293 | 45 | 3 |

The exploratory XAUUSD comparison preserves winter UTC hours and moves openings and closings one hour earlier in summer. It explains the bulk of the fixed-UTC discrepancy. Three March 16–18 opens at 21:00 UTC still fall outside that rule, and the March 8–23 subset has twelve absent 22:00 UTC opens under it. Keep these observations separate from verified broker hours. The former backtest's 17 XAUUSD gap events are 12 March gaps and five gaps around holiday dates. They span 45 H1 slots under that model.

## Historical exceptions and verification status

The six historical re-requests used `ProtoOAGetTrendbarsReq` for XAUUSD with H1 period code 9, a count of 1000, and explicit UTC ranges. The [timestamps-only results](fq-03-spotware-history-recheck.json) preserve each request window and confirmed opens. The table shows absent opens under the exploratory calendar, corroborated by the API. The listed holiday dates are consistent with the [CME holiday calendar](https://www.cmegroup.com/trading-hours). Spotware's exact closure cause and minute boundaries remain unverified.

| Candidate exception | Absent H1 opens in UTC | What the returned bars show |
| --- | --- | --- |
| February 16, Presidents' Day | 20:00, 21:00 | History resumes at 23:00. |
| March 8–23, session shift | Twelve 22:00 opens | March 16–18 also have observed 21:00 opens. |
| April 3, Good Friday | April 2 22:00 and 23:00, then April 3 00:00 through 20:00 | No XAUUSD H1 opens on April 3. |
| June 19, Juneteenth | 18:00 through 20:00 | Last observed H1 open is 17:00. |
| July 3, Independence Day observed | 18:00 through 20:00 | Last observed H1 open is 17:00. |
| September 7, Labor Day | 19:00 and 20:00 | History resumes at 22:00. |

The demo metadata and the observed historical bars are verified for these requests. Full verification requires dated Spotware session overrides and native H4/D1 alignment for the replay period, followed by a separate check on the intended deployment account. The comparison used H1 opens. It provides no evidence of the minute a shortened candle actually closed or the time that candle first reached a consumer. These results are diagnostic and the validator and backtest calendar did not change.
