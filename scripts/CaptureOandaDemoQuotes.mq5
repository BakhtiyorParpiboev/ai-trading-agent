#property description "Record one minute of read-only quotes from the active OANDA demo chart."

void OnStart()
{
   const ulong connection_deadline = GetMicrosecondCount() + 30000000;
   while (!IsStopped() && !TerminalInfoInteger(TERMINAL_CONNECTED) &&
          GetMicrosecondCount() < connection_deadline)
      Sleep(200);

   if (!TerminalInfoInteger(TERMINAL_CONNECTED) ||
       AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO ||
       AccountInfoString(ACCOUNT_SERVER) != "OANDA_Global-Demo-1")
   {
      Print("MT5 capture: a connected OANDA_Global-Demo-1 demo is required.");
      return;
   }

   // Bracket a UTC second boundary with the monotonic clock.
   ulong before = GetMicrosecondCount();
   datetime previous = TimeGMT();
   datetime anchor = previous;
   ulong after = before;
   const ulong anchor_deadline = before + 2000000;
   while (!IsStopped() && anchor == previous && after < anchor_deadline)
   {
      before = after;
      Sleep(1);
      anchor = TimeGMT();
      after = GetMicrosecondCount();
   }

   if (IsStopped() || anchor != previous + 1 || after - before > 100000)
   {
      Print("MT5 capture: unable to bracket a UTC second boundary.");
      return;
   }

   const ulong anchor_width_us = after - before;
   const ulong anchor_center = before + anchor_width_us / 2;
   string filename = StringFormat("mt5-quote-capture-%s-%I64d.csv", _Symbol, (long)anchor);
   int file = FileOpen(filename, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ, ',');
   if (file == INVALID_HANDLE)
   {
      PrintFormat("MT5 capture: could not create %s (error %d).", filename, GetLastError());
      return;
   }

   FileWrite(file, "symbol", "bid", "ask", "tick_time_msc", "observed_utc_msc_estimate",
             "utc_anchor_width_us", "status");
   const int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   int rows = 0;
   while (!IsStopped() && GetMicrosecondCount() - anchor_center < 60000000)
   {
      MqlTick tick;
      bool connected = TerminalInfoInteger(TERMINAL_CONNECTED);
      bool available = connected && SymbolInfoTick(_Symbol, tick);
      ulong observed = GetMicrosecondCount();
      long observed_utc_ms = (long)anchor * 1000 + (long)((observed - anchor_center) / 1000);
      if (!connected)
         FileWrite(file, _Symbol, "", "", "", observed_utc_ms, anchor_width_us, "disconnected");
      else if (!available || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) ||
              tick.bid <= 0 || tick.ask < tick.bid || tick.time_msc <= 0)
         FileWrite(file, _Symbol, "", "", "", observed_utc_ms, anchor_width_us, "unusable_tick");
      else
         FileWrite(file, _Symbol, DoubleToString(tick.bid, digits),
                   DoubleToString(tick.ask, digits), tick.time_msc, observed_utc_ms,
                   anchor_width_us, "ok");
      rows++;
      FileFlush(file);
      Sleep(250);
   }
   FileClose(file);
   PrintFormat("MT5 capture: wrote %d observations to %s.", rows, filename);
}
