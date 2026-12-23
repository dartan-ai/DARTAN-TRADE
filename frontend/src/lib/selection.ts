"use client";

import { useWatchlist } from "./api";
import { usePref } from "./prefs";
import type { Timeframe } from "./types";

/** Activo y temporalidad compartidos por todas las pantallas. */
export function useSelection() {
  const [stored, setSymbol] = usePref<string>("symbol", "");
  const [timeframe, setTimeframe] = usePref<Timeframe>("timeframe", "1h");
  const list = useWatchlist(timeframe);
  const symbol = stored || list.data?.[0]?.symbol || "";
  return { symbol, setSymbol, timeframe, setTimeframe };
}
