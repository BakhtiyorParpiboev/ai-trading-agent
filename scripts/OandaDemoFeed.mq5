#property description "Publish read-only OANDA demo candle snapshots for the Ubuntu agent."

#include "OandaDemoCandleSnapshot.mqh"

input int PublishEverySeconds = 15;

int OnInit()
{
   if (PublishEverySeconds < 1 || !EventSetTimer(PublishEverySeconds))
      return INIT_FAILED;
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTimer()
{
   string pending = StringFormat("mt5-agent-snapshot-%I64d.tmp", ChartID());
   if (WriteOandaDemoSnapshot(pending, false) &&
       !FileMove(pending, 0, "mt5-agent-snapshot.csv", FILE_REWRITE))
      PrintFormat("MT5 feed: could not publish the snapshot (error %d).", GetLastError());
}
