"use client";

import { Check, X } from "lucide-react";
import type { ReactNode } from "react";
import { AssetName } from "@/components/asset-logo";
import { LivePrice } from "@/components/market";
import { cx, Empty, Notice, Panel, Toggle } from "@/components/ui";
import { ago, money, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BotBase, BotDay, LeverageTrade } from "@/lib/types";

export const Side = ({ side }: { side: 1 | -1 }) => <span className="shrink-0 rounded-full border border-line px-2 py-0.5 text-xs text-soft">{side > 0 ? "Al alza" : "A la baja"}</span>;

const follows = (b: BotBase, side: 1 | -1) => (b.now.leader?.[side > 0 ? "up" : "down"] ?? 0) >= b.now.leader_needed;

function Coin({ b, c }: { b: BotBase; c: BotBase["now"]["coins"][number] }) {
  const held = b.open.some((p) => p.symbol === c.symbol);
  const missing = b.needed - c.score;
  const daily = b.readings.find((r) => r.symbol === c.symbol);
  const color = c.side > 0 ? "text-up" : "text-down";
  const [text, cls] = held ? ["Abierta", "text-ink"] : missing > 0 ? [missing === 1 ? "Le falta 1" : `Le faltan ${missing}`, "text-soft"] : follows(b, c.side) ? [c.side > 0 ? "Cumple, sube" : "Cumple, baja", color] : ["Espera a Bitcoin", "text-caution"];
  return (
    <li className="border-b border-line/60 last:border-b-0">
      <details>
        <summary className="flex min-h-12 list-none items-center gap-3 px-4 py-2 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
          <span className="w-20 shrink-0"><AssetName symbol={c.symbol} short /></span>
          <span className="flex shrink-0 gap-1" role="img" aria-label={`Cumple ${c.score} de ${c.checks.length} condiciones ${c.side > 0 ? "al alza" : "a la baja"}`}>
            {c.checks.map((k) => <span key={k.key} className={cx("h-2 w-3.5 rounded-full", k.ok ? (c.side > 0 ? "bg-up" : "bg-down") : "bg-raised")} />)}
          </span>
          <span className="figures ml-auto text-right">
            <span className={cx("block text-sm font-medium", cls)}>{text}</span>
            <span className="block text-xs text-faint"><LivePrice symbol={c.symbol} fallback={c.price} /></span>
          </span>
        </summary>
        <div className="space-y-2 px-4 pb-4 text-sm lg:px-5">
          <ul className="space-y-1 text-soft">
            {c.checks.map((k) => (
              <li key={k.key} className="flex items-start gap-2">
                {k.ok ? <Check className="mt-0.5 size-4 shrink-0 text-up" aria-label="Se cumple" /> : <X className="mt-0.5 size-4 shrink-0 text-faint" aria-label="No se cumple" />}
                {k.text}
              </li>
            ))}
          </ul>
          {daily && <p><span className="text-soft">Su última decisión: </span>{daily.text}</p>}
          {daily && daily.move_pct !== null && <p className="text-soft">La IA calcula que en una semana puede moverse un {pct(daily.move_pct, false, 1)}. No sabe hacia dónde.</p>}
        </div>
      </details>
    </li>
  );
}

export function Watching({ b }: { b: BotBase }) {
  const { now } = b;
  if (now.at === null) return <Panel title="Qué ve ahora mismo" flush><Empty>Está mirando los precios. La primera vez puede tardar un par de minutos.</Empty></Panel>;
  const ready = now.coins.filter((c) => c.score >= b.needed);
  const up = ready.filter((c) => c.side > 0).length, down = ready.length - up;
  const blocked = ready.filter((c) => !follows(b, c.side)).length;
  return (
    <Panel title="Qué ve ahora mismo" aside={`Ha mirado ${ago(now.at)}`} flush>
      <p className="border-b border-line/60 px-4 py-3 text-sm lg:px-5">
        {ready.length ? `Cumplen las ${b.needed} condiciones: ${[up && `${up} al alza`, down && `${down} a la baja`].filter(Boolean).join(" y ")}. ` : `Ninguna cumple las ${b.needed} condiciones que pide${b.both ? "" : " al alza"}. `}
        <span className="text-soft">{blocked ? "Bitcoin no va en esa dirección, así que espera." : "Abre todas las que pueda mientras le quede dinero."} Compara el precio de cada segundo con lo que ha hecho en los últimos meses.</span>
      </p>
      <ul>{now.coins.map((c) => <Coin key={c.symbol} b={b} c={c} />)}</ul>
    </Panel>
  );
}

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

export function NoLearning({ children }: { children: ReactNode }) {
  return <Panel title="Este bot no aprende"><p className="max-w-[75ch] text-sm text-soft">{children}</p></Panel>;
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

export function Option({ label, checked, busy, error, onChange, children }: { label: string; checked: boolean; busy: boolean; error?: string; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <div className="mt-5 border-t border-line pt-4">
      <div className="flex items-center justify-between gap-4">
        <span className="font-medium">{label}</span>
        <Toggle checked={checked} label={label} disabled={busy} onChange={onChange} />
      </div>
      <p className="mt-2 text-sm text-soft">{children}</p>
      {error && <div className="mt-3"><Notice kind="error">{error}</Notice></div>}
    </div>
  );
}
