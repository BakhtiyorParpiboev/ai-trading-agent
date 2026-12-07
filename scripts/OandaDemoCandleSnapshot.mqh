bool DemoConnected()
{
   return TerminalInfoInteger(TERMINAL_CONNECTED) &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER) == "OANDA_Global-Demo-1";
}

string SelectInstrument(string requested)
{
   ResetLastError();
   if (SymbolSelect(requested, true))
      return requested;

   for (int i = 0; i < SymbolsTotal(false); i++)
   {
      string candidate = SymbolName(i, false);
      bool alias = StringFind(candidate, requested + ".") == 0 ||
                   StringFind(candidate, requested + "-") == 0 ||
                   StringFind(candidate, requested + "_") == 0 ||
                   (requested == "XAUUSD" &&
                    (candidate == "GOLD" || StringFind(candidate, "GOLD.") == 0));
      if (alias && SymbolSelect(candidate, true))
         return candidate;
   }
   return "";
}

bool WriteOandaDemoSnapshot(string name, bool report_symbols)
{
   int file = FileOpen(name, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ, ',');
   if (file == INVALID_HANDLE)
   {
      PrintFormat("MT5 candles: could not open output (error %d).", GetLastError());
      return false;
   }
   FileWrite(file, "kind", "symbol", "timeframe", "status", "observed_utc_s",
             "server_time_s", "open", "high", "low", "close", "tick_volume",
             "real_volume", "spread_points", "bid", "ask", "point", "chart_price_mode");

   string symbols[] = {"EURUSD", "XAUUSD", "USDCHF"};
   ENUM_TIMEFRAMES periods[] = {PERIOD_M15, PERIOD_H1, PERIOD_H4, PERIOD_D1};
   for (int s = 0; s < ArraySize(symbols) && !IsStopped() && DemoConnected(); s++)
   {
      string symbol = SelectInstrument(symbols[s]);
      if (symbol == "")
      {
         FileWrite(file, "quote", symbols[s], "", "symbol_unavailable", (long)TimeGMT());
         continue;
      }
      if (report_symbols)
         PrintFormat("MT5 candles: %s resolved to %s.", symbols[s], symbol);
      int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
      double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
      string price_mode = EnumToString((ENUM_SYMBOL_CHART_MODE)SymbolInfoInteger(symbol, SYMBOL_CHART_MODE));
      MqlTick tick;
      if (SymbolInfoTick(symbol, tick) && tick.time_msc > 0 &&
          MathIsValidNumber(tick.bid) && MathIsValidNumber(tick.ask) && tick.bid > 0 && tick.ask >= tick.bid)
         FileWrite(file, "quote", symbol, "", "ok", (long)TimeGMT(), (long)tick.time,
                   "", "", "", "", "", "", "", DoubleToString(tick.bid, digits),
                   DoubleToString(tick.ask, digits), DoubleToString(point, digits), price_mode);
      else
         FileWrite(file, "quote", symbol, "", "quote_unavailable", (long)TimeGMT());

      for (int p = 0; p < ArraySize(periods) && !IsStopped() && DemoConnected(); p++)
      {
         MqlRates bars[];
         int count = CopyRates(symbol, periods[p], 0, 601, bars);
         long observed = (long)TimeGMT();
         string period = EnumToString(periods[p]);
         if (count < 1 || !DemoConnected() ||
             !SeriesInfoInteger(symbol, periods[p], SERIES_SYNCHRONIZED))
         {
            FileWrite(file, "series", symbol, period, "unavailable", observed);
            continue;
         }
         for (int i = 0; i < count; i++)
         {
            FileWrite(file, "bar", symbol, period, i == count - 1 ? "current" : "closed",
                      observed, (long)bars[i].time, DoubleToString(bars[i].open, digits),
                      DoubleToString(bars[i].high, digits), DoubleToString(bars[i].low, digits),
                      DoubleToString(bars[i].close, digits), bars[i].tick_volume,
                      bars[i].real_volume, bars[i].spread, "", "",
                      DoubleToString(point, digits), price_mode);
         }
         FileFlush(file);
      }
   }
   FileWrite(file, "end", "", "", DemoConnected() && !IsStopped() ? "ok" : "interrupted",
             (long)TimeGMT());
   FileClose(file);
   return true;
}
