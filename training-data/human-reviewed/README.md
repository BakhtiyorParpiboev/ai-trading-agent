# V2 human-reviewed samples

These examples were selected and reviewed by the user. Respect the usage assigned to each record. Keep their historical trade plans and review labels as supplied. Current production requirements and human approval are defined in [MVP_SCOPE.md](../../MVP_SCOPE.md).

| Sample | User label | Evidence | Files |
| --- | --- | --- | --- |
| V2-HEALTHY-BEARISH-XAU-001 | Healthy bearish | OANDA XAU/USD short with 4H context, 1H channel and 15M entry. The user reported a real trade closed at +USD 479. | [Trade JSON](healthy-trend/XAU-001/trade.json) · [Human review](healthy-trend/XAU-001/human-review.md) |
| V2-SIDEWAYS-BTC-001 | Sideways / Range | Binance BTC/USDT 15M range and breakout replay. The chart shows the long target reached. | [Trade JSON](sideways-range/BTC-001/trade.json) · [Human review](sideways-range/BTC-001/human-review.md) |
| V2-BULLISH-REVERSAL-XAU-001 | Bullish trend reversal | OANDA XAU/USD weekly gap fill and bounce, 4H resistance breakout, and 15M bullish trigger. Held-out review evidence. | [Trade JSON](trend-reversal/XAU-001/trade.json) · [Human review](trend-reversal/XAU-001/human-review.md) |

Each record separates decision-time observations and planned prices from later outcomes. Screenshot paths are relative to the corresponding trade record. Keep outcome fields and screenshots that show later candles out of decision-time inputs. The current samples have unverified decision cutoffs, so use the original screenshots for review and require independently timestamped evidence for a strict frozen-input replay. Chart checks confirm visible annotations and price movements. Broker execution, macro alignment and replay fills require separate evidence.
