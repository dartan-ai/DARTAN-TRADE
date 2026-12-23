"use client";

import { ChartPanel } from "@/components/chart-panel";
import { useSelection } from "@/lib/selection";

export default function ChartsPage() {
  const s = useSelection();
  return (
    <div className="p-3 lg:p-4">
      <h1 className="sr-only">Charts</h1>
      <ChartPanel symbol={s.symbol} timeframe={s.timeframe} onSymbol={s.setSymbol} onTimeframe={s.setTimeframe} height="h-[calc(100dvh-13rem)] min-h-[30rem]" />
    </div>
  );
}
