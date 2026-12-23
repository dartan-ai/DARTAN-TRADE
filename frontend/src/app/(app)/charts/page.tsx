"use client";

import { ChartPanel } from "@/components/chart-panel";
import { useSelection } from "@/lib/selection";

export default function ChartsPage() {
  const s = useSelection();
  return (
    <div className="p-4 lg:p-8">
      <h1 className="sr-only">Gráfico</h1>
      <ChartPanel symbol={s.symbol} timeframe={s.timeframe} onSymbol={s.setSymbol} onTimeframe={s.setTimeframe} height="h-[calc(100dvh-22rem)] min-h-[22rem] lg:h-[calc(100dvh-15rem)]" />
    </div>
  );
}
