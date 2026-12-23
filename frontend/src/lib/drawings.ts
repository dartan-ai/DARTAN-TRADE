/** Dibujos sobre el gráfico. Se guardan por hora y precio, así que valen en cualquier temporalidad. */
export interface Point {
  time: number;
  price: number;
}
export type Tool = "level" | "line" | "measure";
export interface Drawing {
  id: string;
  kind: "level" | "line";
  a: Point;
  b?: Point;
}
export const POINTS: Record<Tool, 1 | 2> = { level: 1, line: 2, measure: 2 };
export const MAX_DRAWINGS = 30;

/** Posición de una hora en la escala de velas. Entre dos velas interpola; fuera de ellas, prolonga. */
export function toLogical(times: number[], size: number, t: number): number {
  const n = times.length;
  if (!n) return 0;
  if (t <= times[0]!) return (t - times[0]!) / size;
  if (t >= times[n - 1]!) return n - 1 + (t - times[n - 1]!) / size;
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (times[mid]! <= t) lo = mid;
    else hi = mid;
  }
  return lo + (t - times[lo]!) / (times[hi]! - times[lo]!);
}

/** Hora de una posición de la escala, ajustada a la vela más cercana. */
export function toTime(times: number[], size: number, logical: number): number {
  const i = Math.round(logical), n = times.length;
  if (!n) return 0;
  return i < 0 ? times[0]! + i * size : i >= n ? times[n - 1]! + (i - n + 1) * size : times[i]!;
}

export function measure(a: Point, b: Point): { change: number; pct: number; seconds: number } {
  return { change: b.price - a.price, pct: a.price ? (b.price / a.price - 1) * 100 : 0, seconds: Math.abs(b.time - a.time) };
}

export function duration(seconds: number): string {
  const m = Math.round(seconds / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} d ${h % 24} h` : `${d} d`;
}
