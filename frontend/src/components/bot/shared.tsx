"use client";

import { AssetName } from "@/components/asset-logo";
import { cx, Empty, Panel } from "@/components/ui";
import { money, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BotDay, LeverageTrade } from "@/lib/types";

export const Side = ({ side }: { side: 1 | -1 }) => <span className="shrink-0 rounded-full border border-line px-2 py-0.5 text-xs text-soft">{side > 0 ? "Al alza" : "A la baja"}</span>;

/** Cuánto de su dinero usa y cuánto mueve con lo prestado. */
export function InUse({ b }: { b: { equity: number; margin: number; moved: number } }) {
  const used = Math.min(b.margin, Math.max(0, b.equity)), lent = Math.max(0, b.moved - used);
  const rows = [
    ["Tiene", money(b.equity)],
    ["Usa ahora", `${money(used)} (${pct(b.equity > 0 ? (used / b.equity) * 100 : 0, false, 0)})`],
    ["Prestado", lent < 0.01 ? "Nada" : money(lent)],
    ["Mueve en total", money(b.moved)],
  ];
  return (
    <span className="mt-3 block space-y-1 border-t border-line pt-3 text-sm">
      {rows.map(([name, value]) => <span key={name} className="flex justify-between gap-2"><span className="text-soft">{name}</span><span className="font-medium">{value}</span></span>)}
    </span>
  );
}

export function Day({ b }: { b: { day: BotDay } }) {
  return (
    <Panel title="Últimas 24 horas" aside={b.day.closed > 0 ? <span className={cx("figures font-semibold", tone(b.day.pnl))}>{money(b.day.pnl, true)}</span> : undefined}>
      <p className="max-w-[75ch]">{b.day.text}</p>
    </Panel>
  );
}

/** Cada operación cerrada: al pulsarla cuenta por qué entró, qué pasó y qué pagó. */
export function ClosedTrades({ b }: { b: { closed: LeverageTrade[] } }) {
  if (!b.closed.length) return null;
  return (
    <Panel title="Operaciones cerradas" aside="Pulsa una para ver qué pasó" flush>
      <ul className="max-h-[36rem] overflow-y-auto">
        {b.closed.map((p) => {
          const rows: [string, string][] = [
            ["Entró", `${price(p.entry_price)}, el ${shortDateTime(p.opened_at)}`],
            ["Salió", `${price(p.exit_price)}, el ${shortDateTime(p.closed_at!)}`],
            ["Movió", p.leverage > 1 ? `${money(p.moved)} (x${p.leverage})` : money(p.moved)],
            ["Costes", money(p.fees + p.funding)],
          ];
          return (
            <li key={p.id} className="border-b border-line/60 last:border-b-0">
              <details>
                <summary className="flex min-h-12 list-none items-baseline justify-between gap-3 px-4 py-3 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
                  <span className="min-w-0">
                    <span className="flex items-center gap-2"><AssetName symbol={p.symbol} short /><Side side={p.side} /></span>
                    <span className="mt-1 block text-xs text-faint">{p.exit_label}. {shortDateTime(p.closed_at!)}</span>
                  </span>
                  <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)}</span>
                </summary>
                <div className="space-y-3 px-4 pb-4 text-sm lg:px-5">
                  <p className="max-w-[75ch]">{p.story}</p>
                  <dl className="figures grid gap-x-6 gap-y-1 sm:grid-cols-2">
                    {rows.map(([name, value]) => <div key={name} className="flex justify-between gap-3"><dt className="text-soft">{name}</dt><dd className="text-right">{value}</dd></div>)}
                  </dl>
                  <div className="max-w-[75ch] text-soft">
                    <p className="font-medium text-ink">Lo que decidió al abrir</p>
                    <p className="mt-1">{p.why}</p>
                    {!!p.saw?.length && <ul className="mt-1 list-disc space-y-1 pl-5">{p.saw.map((x) => <li key={x}>{x}</li>)}</ul>}
                  </div>
                </div>
              </details>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}

export function Diary({ b }: { b: { diary: { at: string; kind: string; text: string }[] } }) {
  if (!b.diary.length) return <Empty>Aquí contará cada cosa que haga y por qué.</Empty>;
  return (
    <ul className="max-h-96 overflow-y-auto">
      {b.diary.map((d, i) => (
        <li key={`${d.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
          <p className={d.kind === "wait" ? "text-soft" : d.kind === "liquidated" ? "text-down" : undefined}>{d.text}</p>
          <p className="mt-0.5 text-xs text-faint">{shortDateTime(d.at)}</p>
        </li>
      ))}
    </ul>
  );
}
