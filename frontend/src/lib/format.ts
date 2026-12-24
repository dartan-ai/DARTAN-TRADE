const nf = (min: number, max: number, extra: Intl.NumberFormatOptions = {}) =>
  new Intl.NumberFormat("es-ES", { minimumFractionDigits: min, maximumFractionDigits: max, useGrouping: true, ...extra });

export const DASH = "–";
const missing = (v: number | null | undefined): v is null | undefined => v == null || !Number.isFinite(v);

/** Decimales según la magnitud, para que DOGE y BTC se lean con la misma precisión relativa. */
export function priceDecimals(v: number): number {
  const a = Math.abs(v);
  return a >= 1000 ? 2 : a >= 10 ? 3 : a >= 1 ? 4 : a >= 0.01 ? 5 : 8;
}

export function price(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const d = priceDecimals(v);
  return nf(Math.min(2, d), d).format(v);
}

export function money(v: number | null | undefined, signed = false): string {
  if (missing(v)) return DASH;
  const clean = Math.abs(v) < 0.005 ? 0 : v;
  return nf(2, 2, signed ? { signDisplay: "exceptZero" } : {}).format(clean);
}

export function pct(v: number | null | undefined, signed = false, digits = 2): string {
  if (missing(v)) return DASH;
  const clean = Math.abs(v) < 0.5 * 10 ** -digits ? 0 : v;
  return `${nf(digits, digits, signed ? { signDisplay: "exceptZero" } : {}).format(clean)} %`;
}

export function num(v: number | null | undefined, digits = 2): string {
  return missing(v) ? DASH : nf(digits, digits).format(v);
}

export function qty(v: number | null | undefined): string {
  return missing(v) ? DASH : new Intl.NumberFormat("es-ES", { maximumSignificantDigits: 7 }).format(v);
}

/** En español, "billón" es 10^12: se usa "mil M" para 10^9 y se evita la confusión con el inglés. */
export function compact(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const a = Math.abs(v);
  if (a >= 1e12) return `${nf(2, 2).format(v / 1e12)} billones`;
  if (a >= 1e9) return `${nf(1, 1).format(v / 1e9)} mil M`;
  if (a >= 1e6) return `${nf(1, 1).format(v / 1e6)} M`;
  if (a >= 1e3) return `${nf(1, 1).format(v / 1e3)} mil`;
  return nf(0, 0).format(v);
}

const date = (v: string | number) => new Date(typeof v === "number" ? v * 1000 : v);

export const dateTime = (v: string | number) =>
  date(v).toLocaleString("es-ES", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export const shortDateTime = (v: string | number) => date(v).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" });

export const fullDateTime = (v: string | number) => date(v).toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "medium" });

export function ago(v: string | number, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - date(v).getTime()) / 1000));
  if (s < 60) return `hace ${s} s`;
  if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
  return `hace ${Math.floor(s / 86400)} d`;
}

export const tone = (v: number | null | undefined) =>
  missing(v) || Math.abs(v) < 0.005 ? "text-soft" : v > 0 ? "text-up" : "text-down";

/** Acepta coma o punto decimal. Devuelve null si no es un número positivo completo. */
export function parseDecimal(raw: string): number | null {
  const s = raw.trim().replace(/\s/g, "");
  if (!/^\d+([.,]\d+)?$/.test(s)) return null;
  const v = Number(s.replace(",", "."));
  return Number.isFinite(v) && v > 0 ? v : null;
}

/** Como `parseDecimal`, pero admite cero. */
export const parseAmount = (raw: string): number | null => (/^\s*0+([.,]0+)?\s*$/.test(raw) ? 0 : parseDecimal(raw));

export const day = (t: number) => new Date(t * 1000).toLocaleDateString("es-ES", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });

/** Valor para un campo editable: sin separador de miles y con coma decimal. */
export const editable = (v: number) => v.toFixed(priceDecimals(v)).replace(/\.?0+$/, "").replace(".", ",");

export const BASIS = { "24h": "24 h", utc_day: "desde 00:00 UTC" } as const;
/** Kraken añade una «x» minúscula a las acciones y fondos tokenizados: AAPLx/USD se enseña como AAPL/USD. */
export const label = (symbol: string) => symbol.replace(/x(?=\/|$)/, "");
export const base = (symbol: string) => label(symbol).split("/")[0] ?? symbol;

const PROVIDERS: Record<string, string> = { kraken: "Kraken", kraken_tokens: "Kraken", binance: "Binance", simulated: "el mercado simulado" };
export const providerName = (id: string | null) => (id ? (PROVIDERS[id] ?? id) : "el proveedor");
