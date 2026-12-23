import type { CandleData, Quote, Timeframe } from "./types";

export const TF_SECONDS: Record<Timeframe, number> = { "1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800 };

export interface LiveBar {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

/**
 * Vela en curso a partir de la última cargada, la que ya se estaba formando y un precio nuevo.
 * Solo cuentan operaciones: una vela nueva empieza cuando cambia el precio de la última, no con el reloj.
 */
export function nextBar(loaded: CandleData["candles"][number], forming: LiveBar | null, quote: Pick<Quote, "last" | "received_at">, previousLast: number | null, size: number): LiveBar | null {
  const [t, open, high, low, close] = loaded;
  const bar = !forming || forming.time < t ? { time: t, open, high, low, close } : forming.time === t ? { time: t, open, high: Math.max(high, forming.high), low: Math.min(low, forming.low), close: forming.close } : forming;
  const { last, received_at: at } = quote;
  if (at < bar.time) return bar;
  if (at < bar.time + size) return { ...bar, high: Math.max(bar.high, last), low: Math.min(bar.low, last), close: last };
  if (previousLast === null || previousLast === last) return bar;
  const time = bar.time + Math.floor((at - bar.time) / size) * size;
  return { time, open: last, high: last, low: last, close: last };
}
