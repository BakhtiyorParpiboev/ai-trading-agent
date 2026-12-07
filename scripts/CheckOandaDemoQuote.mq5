#property description "Read the latest quote from the active OANDA Global Markets demo chart."

void OnStart()
{
   if (!TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("MT5 quote check: the terminal is disconnected.");
      return;
   }

   if (AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO ||
       AccountInfoString(ACCOUNT_SERVER) != "OANDA_Global-Demo-1")
   {
      Print("MT5 quote check: sign in to the OANDA_Global-Demo-1 demo.");
      return;
   }

   MqlTick tick;
   ResetLastError();
   if (!SymbolInfoTick(_Symbol, tick))
   {
      PrintFormat("MT5 quote check: no tick for %s (error %d).", _Symbol, GetLastError());
      return;
   }

   if (!MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) ||
       tick.bid <= 0 || tick.ask < tick.bid || tick.time_msc <= 0)
   {
      PrintFormat("MT5 quote check: unusable quote for %s.", _Symbol);
      return;
   }

   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   PrintFormat("MT5 quote check: symbol=%s bid=%s ask=%s tick_time_msc=%I64d observed_at_utc=%s",
               _Symbol, DoubleToString(tick.bid, digits), DoubleToString(tick.ask, digits),
               tick.time_msc, TimeToString(TimeGMT(), TIME_DATE | TIME_SECONDS));
}
