#property description "Export recent chart candles and current bid/ask from the OANDA demo."

#include "OandaDemoCandleSnapshot.mqh"

void OnStart()
{
   const ulong deadline = GetMicrosecondCount() + 30000000;
   while (!IsStopped() && !DemoConnected() && GetMicrosecondCount() < deadline)
      Sleep(200);
   if (IsStopped() || !DemoConnected())
   {
      Print("MT5 candles: a connected OANDA_Global-Demo-1 demo is required.");
      return;
   }

   string name = StringFormat("mt5-candles-%I64d.csv", (long)TimeGMT());
   if (WriteOandaDemoSnapshot(name, true))
      PrintFormat("MT5 candles: wrote %s.", name);
}
