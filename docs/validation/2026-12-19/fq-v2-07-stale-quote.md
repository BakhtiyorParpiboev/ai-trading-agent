# FQ-V2-07 · Analysis during stale quotes

The standalone cTrader diagnostics now display analysis for fully validated, completed candles while carrying `STALE_QUOTE` and `quote_stale: true`. Fresh quote recovery reuses that candle's analysis. The local SQLite ledger stores each analysis with its candle input fingerprint and reloads it after restart. A changed candle input is shown as `REVISED_INPUT`, so the prior analysis is not presented as an assessment of the revised data.

The existing manual-entry gate requires a quote no older than three seconds. The candidate-aware preflight also checks that the review is still eligible. Missing or invalid candles and unverified market state still block analysis. The H1 candidate watcher retains the original review evidence and shows current quote state separately.

| Scenario | Verified behavior |
| --- | --- |
| M5 quote age 5.001 s; M15 10.001 s; H1 15.001 s | Each result reported `STALE_QUOTE` and displayed the completed-candle analysis. |
| Confirmed H1 candidate, quote age 3.001 s | Manual-entry preflight blocked with `STALE_QUOTE` and `BLOCK_QUOTE` for spread. |
| Same candidate, quote age 3.000 s with valid spread evidence | Manual-entry preflight passed within the active review window. |
| Quote recovery and collector restart | The same candle used the saved diagnostic and ran the classifier only once. |
| Missing or invalid candle, or a revised input after analysis | Missing and invalid evidence blocked analysis. A revision withheld the earlier diagnostic. |
| Expired candidate | A refreshed quote could not make the expired case eligible again. |

All 126 Django tests passed in isolated PostgreSQL, and all 30 standalone quote and replay tests passed. The controlled-clock fixtures exercised the local behavior and the Node transport tests used the mocked cTrader peer. These tests did not create broker orders or measure stale-quote recovery on the deployed collector.
