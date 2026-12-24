import { parseDecimal } from "./format";

export interface Part { symbol: string; weight: string }

/** Reparto a partes iguales que suma exactamente 100: lo que sobra al redondear va a los primeros. */
export function evenly(symbols: string[]): Part[] {
  const each = Math.floor(100 / symbols.length);
  const left = 100 - each * symbols.length;
  return symbols.map((symbol, i) => ({ symbol, weight: String(each + (i < left ? 1 : 0)) }));
}

/** Suma de los porcentajes; null si alguno no es un número positivo. */
export function total(parts: Part[]): number | null {
  const n = parts.map((p) => parseDecimal(p.weight));
  return n.some((v) => v === null) ? null : Math.round(n.reduce<number>((a, v) => a + v!, 0) * 100) / 100;
}
