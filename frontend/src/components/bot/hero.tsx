"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Side } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, Confirm, cx, Empty, Notice, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, price, tone } from "@/lib/format";
import type { AnyBot, BotId } from "@/lib/types";

export const REFRESH = ["bots"];

export const NAMES: Record<BotId, string> = {
  goal: "Objetivo grande", leverage: "Apalancado", plain: "Sin apalancar", practice: "De prácticas", gold: "Oro y bolsa", turbo: "Estilo MetaTrader",
};

export const about = (b: AnyBot) => ({
  goal: `La IA mueve ${b.leverage} veces su dinero para intentar llegar a ${num(b.goal ?? 0, 0)}.`,
  leverage: `La IA mueve ${b.leverage} veces su dinero.`,
  plain: `La IA, sin dinero prestado, en ${b.slots} operaciones como mucho.`,
  practice: `La IA, sin dinero prestado, en ${b.slots} apuestas más pequeñas. Siempre está lleno: es el que más opera.`,
  turbo: `Jugadas de segundos moviendo ${b.leverage} veces su dinero. Juega solo con ${num(b.budget, 0)} y retira lo que gana.`,
  gold: "Sigue las subidas del oro y de diez acciones y fondos, sin dinero prestado.",
})[b.id];

/** Su dinero en los últimos minutos, un punto por segundo. */
function Curve({ b }: { b: AnyBot }) {
  const v = b.curve;
  if (v.length < 2) return null;
  const low = Math.min(...v), high = Math.max(...v), room = Math.max(high - low, b.budget * 0.001), mid = (high + low) / 2;
  const y = (x: number) => 50 - ((x - mid) / room) * 80;
  const last = v.at(-1)!, change = last - v[0]!, side = change >= 0 ? "text-up" : "text-down";
  return (
    <figure className="mt-4">
      <div className="relative h-28">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className={cx("size-full", side)} role="img" aria-label={`Su dinero en directo: ${money(last)}, ${money(change, true)} desde que empieza la línea`}>
          <polyline points={v.map((x, i) => `${(i / (v.length - 1)) * 100},${y(x)}`).join(" ")} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        </svg>
        <span className={cx("absolute right-0 size-2.5 translate-x-1/2 -translate-y-1/2 rounded-full bg-current", side)} style={{ top: `${y(last)}%` }} />
      </div>
      <figcaption className="figures mt-1 flex flex-wrap justify-between gap-x-3 text-xs text-faint">
        <span>Últimos {v.length < 120 ? `${v.length} segundos` : `${Math.round(v.length / 60)} minutos`}, en directo</span>
        <span>De {money(low)} a {money(high)}. Cambio: <span className={side}>{money(change, true)}</span></span>
      </figcaption>
    </figure>
  );
}

function Goal({ b, goal }: { b: AnyBot; goal: number }) {
  const at = (v: number) => Math.min(100, Math.max(0, (v / goal) * 100));
  return (
    <div className="mt-4">
      <div role="progressbar" aria-label="Avance hacia el objetivo" aria-valuemin={0} aria-valuemax={goal} aria-valuenow={Math.round(Math.max(0, b.equity))} className="relative h-4 overflow-hidden rounded-full bg-raised">
        <span className={cx("absolute inset-y-0 left-0 rounded-full", b.equity >= b.budget ? "bg-up" : "bg-down")} style={{ width: `${at(b.equity)}%` }} />
        <span className="absolute inset-y-0 w-0.5 bg-ink" style={{ left: `${at(b.budget)}%` }} />
      </div>
      <div className="figures mt-1.5 flex justify-between text-xs text-faint"><span>La raya es su punto de partida: {num(b.budget, 0)}</span><span>Objetivo: {num(goal, 0)}</span></div>
      {!b.reached && <p className="mt-2 text-sm text-soft">Le faltan {money(goal - b.equity)}. Lo máximo que ha tenido en este intento son {money(b.best ?? b.equity)}.</p>}
    </div>
  );
}

export function Hero({ b }: { b: AnyBot }) {
  const [selling, setSelling] = useState(false);
  const save = useAction((enabled: boolean) => api(`/bot/${b.id}`, { method: "PUT", body: { enabled } }), REFRESH);
  const stop = useAction(() => api(`/bot/${b.id}/stop`, { method: "POST" }), REFRESH, () => setSelling(false));
  const restart = useAction(() => api(`/bot/${b.id}/restart`, { method: "POST" }), REFRESH);
  const problem = save.error ?? restart.error, on = b.enabled || b.reached;
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">{NAMES[b.id]}, intento {b.attempt}</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", on ? "text-up" : "text-soft")}>{b.reached ? "Objetivo conseguido" : b.enabled ? "Encendido" : "Apagado"}</p>
        </div>
        {!b.reached && <Toggle checked={b.enabled} label={`Encender el bot «${NAMES[b.id]}»`} disabled={save.isPending} onChange={(v) => save.mutate(v)} />}
      </div>
      <div className="figures mt-5 flex flex-wrap items-baseline justify-between gap-x-4">
        <span className="text-3xl font-semibold">{money(b.equity)} <span className="text-base font-normal text-soft">{b.currency}</span></span>
        <span className={cx("font-medium", tone(b.pnl) || "text-soft")}>{money(b.pnl, true)} ({pct((b.pnl / b.budget) * 100, true, 1)})</span>
      </div>
      <Curve b={b} />
      {b.goal !== undefined && <Goal b={b} goal={b.goal} />}
      {b.kind === "burst" && <p className="mt-3 max-w-[75ch] text-sm text-soft">Esto es lo que tiene en juego. Cada vez que cierra una jugada retira lo que pase de {num(b.budget, 0)}{b.taken > 0 ? <>. En este intento ya ha retirado <strong className="text-up">{money(b.taken)}</strong></> : null}.</p>}
      <p className="mt-3 max-w-[75ch]">{b.headline}</p>
      {b.enabled && b.checked_at !== null && <p className="mt-1 text-sm text-faint">Ha mirado el mercado {ago(b.checked_at)}. Decide cada segundo.</p>}
      {problem && <div className="mt-3"><Notice kind="error">{problem.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Mueve ahora" value={money(b.moved)} sub={b.moved ? `${num(b.moved / Math.max(b.equity, 1), 1)} veces lo que tiene` : "Nada abierto"} />
        <Stat label={b.kind === "burst" ? "Le cierran todo" : "Lo perdería todo"} value={b.liquidation_drop_pct === null ? "Sin riesgo ahora" : pct(b.liquidation_drop_pct, false, b.kind === "burst" ? 2 : 0)} sub={b.liquidation_drop_pct === null ? "Nada abierto" : b.kind === "burst" ? "si el precio va en contra eso" : "si todo va en contra a la vez"} />
        <Stat label="Costes" value={money(b.fees + b.funding)} sub="en este intento" />
        <Stat label="Operaciones" value={`${b.open.length} ${b.open.length === 1 ? "abierta" : "abiertas"}`} sub={`${b.closed.length} cerradas en este intento`} />
      </dl>
      <div className="mt-4 flex flex-wrap gap-3">
        {b.open.length > 0 && <Button small onClick={() => setSelling(true)}>Vender todo y apagar</Button>}
        {(b.reached || !b.enabled) && !b.open.length && b.closed.length > 0 && <Button small busy={restart.isPending} onClick={() => restart.mutate(undefined)}>Empezar otro intento con {num(b.budget, 0)}</Button>}
      </div>
      <Confirm open={selling} title={`Vender todo y apagar «${NAMES[b.id]}»`} action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Cierra sus {b.open.length} operaciones al precio actual y lo apaga. Los otros bots no se tocan.</p>
      </Confirm>
    </section>
  );
}

export function OpenTrades({ b }: { b: AnyBot }) {
  if (!b.open.length) return <Empty>Ahora no tiene nada abierto.</Empty>;
  return (
    <ul>
      {b.open.map((p) => (
        <li key={p.id} className="border-b border-line/60 p-4 last:border-b-0 lg:px-5">
          <div className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2"><AssetName symbol={p.symbol} short /><Side side={p.side} />{p.leverage > 1 && <span className="text-sm text-soft">x{p.leverage}</span>}</span>
            <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)}</span>
          </div>
          <p className="mt-2 max-w-[75ch] text-sm text-soft">{p.why}</p>
          <p className="figures mt-1 text-xs text-faint">Abierta {ago(p.opened_at)} a {price(p.entry_price)}. Ahora está a <LivePrice symbol={p.symbol} fallback={p.mark} /> y cierra si {p.side > 0 ? "baja" : "sube"} a {price(p.stop_loss)}. Costes hasta ahora: {money(p.fees + p.funding)}.</p>
        </li>
      ))}
    </ul>
  );
}
