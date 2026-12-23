"use client";

import { X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, query, useAction, useSymbols, useWatchlist } from "@/lib/api";
import { BASIS, base, compact, num, pct, price, providerName, tone } from "@/lib/format";
import { useQuote } from "@/lib/live";
import type { Quote, Timeframe, WatchRow } from "@/lib/types";
import { Button, cx, Empty, Result, TrendTag } from "./ui";

/** Precio que destella en el sentido del último cambio. */
export function LivePrice({ symbol, fallback, className }: { symbol: string; fallback?: number | null; className?: string }) {
  const q = useQuote(symbol);
  const value = q?.last ?? fallback;
  const previous = useRef(value);
  const [flash, setFlash] = useState<{ dir: "up" | "down"; n: number } | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = value;
    if (before != null && value != null && before !== value) setFlash((f) => ({ dir: value > before ? "up" : "down", n: (f?.n ?? 0) + 1 }));
  }, [value]);
  return (
    <span key={flash?.n} className={cx("rounded-sm", className)} style={flash ? { animation: `tick-${flash.dir} 700ms ease-out` } : undefined}>
      {price(value)}
    </span>
  );
}

export function LiveChange({ symbol, fallback, showBasis }: { symbol: string; fallback?: Quote | null; showBasis?: boolean }) {
  const q = useQuote(symbol) ?? fallback;
  return (
    <span className={tone(q?.change_pct)} title={q ? `Variación ${BASIS[q.change_basis]}` : undefined}>
      {pct(q?.change_pct, true)}
      {q && (showBasis || q.change_basis !== "24h") && <span className="ml-1 text-xs text-faint">{showBasis ? BASIS[q.change_basis] : "hoy"}</span>}
    </span>
  );
}

export function SymbolSelect({ id, value, onChange, optional }: { id?: string; value: string; onChange: (s: string) => void; optional?: string }) {
  const symbols = useSymbols();
  const known = symbols.data ?? [];
  return (
    <select id={id} aria-label={id ? undefined : "Activo"} className="field" value={value} onChange={(e) => onChange(e.target.value)}>
      {optional && <option value="">{optional}</option>}
      {value && !known.some((s) => s.symbol === value) && <option value={value}>{value}</option>}
      {known.map((s) => (
        <option key={s.symbol} value={s.symbol}>
          {s.symbol}
        </option>
      ))}
    </select>
  );
}

export function SignalCell({ row }: { row: WatchRow }) {
  if (row.error) return <span className="text-caution" title={row.error}>Sin datos</span>;
  if (!row.signal) return <span className="text-faint">Calculando</span>;
  const { direction, score, summary } = row.signal;
  if (!direction)
    return (
      <span className="text-faint" title={summary}>
        Sin señal
      </span>
    );
  return (
    <span title={summary}>
      <TrendTag direction={direction === "long" ? "up" : "down"}>
        {direction === "long" ? "Alcista" : "Bajista"} {score}
      </TrendTag>
    </span>
  );
}

export function Watchlist({ timeframe, selected, onSelect, dense }: { timeframe: Timeframe; selected?: string; onSelect: (s: string) => void; dense?: boolean }) {
  const list = useWatchlist(timeframe);
  const remove = useAction((s: string) => api(`/watchlist${query({ symbol: s })}`, { method: "DELETE" }), ["watchlist"]);
  return (
    <Result of={list}>
      {(rows) =>
        rows.length === 0 ? (
          <Empty action={<Link href="/markets" className="text-info hover:underline">Buscar activos en Markets</Link>}>La lista está vacía.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className={cx("grid-table", dense && "[&_td]:px-2 [&_th]:px-2 [&_td:first-child]:pl-4 [&_th:first-child]:pl-4")}>
              <thead>
                <tr>
                  <th>Activo</th>
                  <th className="num">Precio</th>
                  <th className="num">Var.</th>
                  {!dense && <th className="num">Volumen</th>}
                  {!dense && <th className="num">Spread</th>}
                  <th>{dense ? "Tend." : `Tendencia ${timeframe}`}</th>
                  <th>Señal</th>
                  {!dense && <th />}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.symbol} className={cx("hover:bg-raised/60", r.symbol === selected && "bg-raised")}>
                    <td className={cx(r.symbol === selected && "shadow-[inset_2px_0_0_var(--color-info)]")}>
                      <button type="button" onClick={() => onSelect(r.symbol)} className="font-semibold hover:text-info" title={`Ver ${r.symbol}`}>
                        {base(r.symbol)}
                      </button>
                      {!dense && r.quote && <span className="ml-2 text-xs text-faint">{providerName(r.quote.provider)}, {r.quote.market}</span>}
                    </td>
                    <td className="num">
                      <LivePrice symbol={r.symbol} fallback={r.quote?.last} />
                    </td>
                    <td className="num">
                      <LiveChange symbol={r.symbol} fallback={r.quote} />
                    </td>
                    {!dense && <td className="num text-soft">{compact(r.quote?.quote_volume)}</td>}
                    {!dense && <td className="num text-soft">{r.quote?.spread_pct == null ? "–" : `${num(r.quote.spread_pct, 3)} %`}</td>}
                    <td>
                      {dense ? (
                        <TrendTag direction={r.trend?.direction ?? null}>
                          <span className="sr-only">{r.trend?.label}</span>
                        </TrendTag>
                      ) : (
                        <TrendTag direction={r.trend?.direction ?? null}>
                          {r.trend?.label} <span className="text-faint">{r.trend?.phase.toLowerCase()}</span>
                        </TrendTag>
                      )}
                    </td>
                    <td>
                      <SignalCell row={r} />
                    </td>
                    {!dense && (
                      <td className="num">
                        <Button small variant="quiet" aria-label={`Quitar ${r.symbol} de la lista`} disabled={remove.isPending} onClick={() => remove.mutate(r.symbol)}>
                          <X className="size-3.5" aria-hidden />
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      }
    </Result>
  );
}
