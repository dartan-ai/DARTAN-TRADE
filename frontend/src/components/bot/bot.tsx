"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { ClosedTrades, Day, Diary, Side } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, Confirm, cx, Empty, Notice, Panel, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BotId, BotView, TestedPeriod } from "@/lib/types";

const REFRESH = ["bots"];

export const NAMES: Record<BotId, string> = {
  goal: "Objetivo grande", leverage: "Apalancado", plain: "Sin apalancar", practice: "De prácticas", gold: "Oro y bolsa",
};

export const about = (b: BotView) => ({
  goal: `La IA mueve ${b.leverage} veces su dinero para intentar llegar a ${num(b.goal ?? 0, 0)}.`,
  leverage: `La IA mueve ${b.leverage} veces su dinero.`,
  plain: `La IA, sin dinero prestado, en ${b.slots} operaciones como mucho.`,
  practice: `La IA, sin dinero prestado, en ${b.slots} apuestas más pequeñas. Es la que más experiencia coge.`,
  gold: "Sigue las subidas del oro y de diez acciones y fondos, sin dinero prestado.",
})[b.id];

function Goal({ b, goal }: { b: BotView; goal: number }) {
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

function Hero({ b }: { b: BotView }) {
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
      {b.goal !== undefined && <Goal b={b} goal={b.goal} />}
      <p className="mt-3 max-w-[75ch]">{b.headline}</p>
      {b.enabled && b.checked_at !== null && <p className="mt-1 text-sm text-faint">Ha mirado el mercado {ago(b.checked_at)}. Decide cada segundo.</p>}
      {problem && <div className="mt-3"><Notice kind="error">{problem.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Mueve ahora" value={money(b.moved)} sub={b.moved ? `${num(b.moved / Math.max(b.equity, 1), 1)} veces lo que tiene` : "Nada abierto"} />
        <Stat label="Lo perdería todo" value={b.liquidation_drop_pct === null ? "Sin riesgo ahora" : pct(b.liquidation_drop_pct, false, 0)} sub={b.liquidation_drop_pct === null ? "Nada abierto" : "si todo va en contra a la vez"} />
        <Stat label="Costes" value={money(b.fees + b.funding)} sub="en este intento" />
        <Stat label="Operaciones" value={`${b.open.length} abiertas`} sub={`${b.closed.length} cerradas`} />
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

function OpenTrades({ b }: { b: BotView }) {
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

function Sees({ b }: { b: BotView }) {
  return (
    <Panel title="Qué ve ahora mismo" aside={b.checked_at !== null ? `Ha mirado ${ago(b.checked_at)}` : undefined} flush>
      {!b.sees.length ? <Empty>Está cargando precios. Tarda un par de minutos al arrancar.</Empty> : (
        <ul>
          {b.sees.map((r) => (
            <li key={r.symbol} className="border-b border-line/60 last:border-b-0">
              <details>
                <summary className="flex min-h-12 list-none items-center gap-3 px-4 py-2 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
                  <span className="min-w-0">
                    <AssetName symbol={r.symbol} short />
                    {b.kind === "trend" && <span className="block truncate text-xs text-faint">{r.name}</span>}
                  </span>
                  <span className="figures ml-auto shrink-0 text-right">
                    <span className={cx("block text-sm font-medium", r.held ? "text-ink" : r.good ? (r.side > 0 ? "text-up" : "text-down") : "text-soft")}>
                      {r.held ? "Abierta" : b.kind === "trend" ? (r.count === null ? "Esperando" : `${r.count} de ${r.of} suben`) : r.expected_pct === null ? "Nada claro" : `${r.side > 0 ? "Al alza" : "A la baja"}: ${pct(r.expected_pct, true, 1)}`}
                    </span>
                    {r.price !== null && <span className="block text-xs text-faint"><LivePrice symbol={r.symbol} fallback={r.price} /></span>}
                  </span>
                </summary>
                <div className="space-y-2 px-4 pb-4 text-sm lg:px-5">
                  <p>{r.text}</p>
                  {r.checks.length > 0 && <ul className="list-disc space-y-1 pl-5 text-soft">{r.checks.map((c) => <li key={c}>{c}</li>)}</ul>}
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      <p className="border-t border-line px-4 py-3 text-xs text-faint lg:px-5">
        {b.kind === "ai" ? "El porcentaje es lo que la IA calcula que se gana de media en ocasiones parecidas, después de costes y sin dinero prestado. En cada una puede ganar mucho más o perder." : "Cuantos más periodos suben, más compra."}
      </p>
    </Panel>
  );
}

function Tested({ b }: { b: BotView }) {
  const [picked, setPicked] = useState(b.leverage);
  const save = useAction((leverage: number) => api(`/bot/${b.id}`, { method: "PUT", body: { enabled: b.enabled, leverage } }), REFRESH);
  const periods = (b.tested.levels.find((l) => l.leverage === picked) ?? b.tested.levels[0]!).periods;
  const rows: [string, (p: TestedPeriod) => string][] = [
    ["La cuenta de en medio acabó con", (p) => num(p.middle, 0)],
    ["Perdieron dinero", (p) => `${p.lost_pct} de 100`],
    ["Una de cada diez acabó con menos de", (p) => num(p.low, 0)],
    ["Una de cada diez acabó con más de", (p) => num(p.high, 0)],
    ...(b.leverage > 1 ? [["Se quedaron casi sin nada", (p: TestedPeriod) => `${p.ruined_pct} de 100`] as [string, (p: TestedPeriod) => string]] : []),
    ...(b.goal ? [[`Llegaron a ${num(b.goal, 0)}`, (p: TestedPeriod) => `${p.reached_pct} de 100`] as [string, (p: TestedPeriod) => string]] : []),
  ];
  return (
    <Panel title="Qué habría hecho en el pasado" flush>
      {b.levels.length > 1 && (
        <div className="border-b border-line p-4 lg:px-5">
          <div role="group" aria-label="Apalancamiento" className="flex gap-2">
            {b.levels.map((l) => (
              <button key={l} type="button" aria-pressed={l === picked} onClick={() => setPicked(l)} className={cx("h-11 flex-1 rounded-sm border text-base font-semibold", l === picked ? "border-brand bg-raised text-brand" : "border-line text-soft hover:bg-raised")}>x{l}</button>
            ))}
          </div>
          {picked !== b.leverage && <Button className="mt-3" busy={save.isPending} onClick={() => save.mutate(picked)}>Usar x{picked}</Button>}
          {save.error && <div className="mt-3"><Notice kind="error">{save.error.message}</Notice></div>}
        </div>
      )}
      <p className="p-4 text-sm text-soft lg:px-5">{num(b.tested.accounts, 0)} cuentas de prueba de 500, empezadas en días distintos y seguidas durante un año o hasta donde hay precios. Con comisiones.</p>
      <div className="overflow-x-auto border-t border-line">
        <table className="grid-table table-fixed">
          <thead><tr><th className="w-2/5 whitespace-normal!">Empezadas</th>{periods.map((p) => <th key={p.name} className="num whitespace-normal!">{p.name}</th>)}</tr></thead>
          <tbody>
            {rows.map(([name, value]) => (
              <tr key={name}><td className="whitespace-normal! text-soft">{name}</td>{periods.map((p) => <td key={p.name} className="num">{value(p)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="max-w-[80ch] space-y-2 border-t border-line p-4 text-sm text-soft lg:px-5">
        {b.kind === "ai" ? (
          <>
            <p>En cada fecha, la IA solo había aprendido con precios anteriores. Se probó con 20 grupos de 12 criptomonedas, también de las que luego se hundieron. Eligiendo entre las mismas ocasiones al azar, sin la IA, las cuentas acabaron peor.</p>
            <p>La ganancia depende de unas pocas operaciones muy buenas, así que puede pasar meses sin ganar. Las reglas se eligieron entre muchas probadas con estos mismos años: con precios nuevos lo normal es que salga algo peor.</p>
          </>
        ) : (
          <p>Perdió de 2021 a 2023 y ganó después, sobre todo por el oro. Las acciones de la prueba son grandes hoy porque subieron, y eso mejora algo sus cifras.</p>
        )}
      </div>
    </Panel>
  );
}

function Learning({ b }: { b: BotView }) {
  const { total, side, what } = b.lessons;
  return (
    <Panel title="Qué ha aprendido y cómo le va" flush>
      <div className="max-w-[80ch] space-y-2 p-4 text-sm lg:px-5">
        <p>{b.kind === "ai" ? "La IA ya sabe lo que aprendió de 91.372 operaciones pasadas con 104 criptomonedas. Lo que haga ahora se apunta aquí, pero todavía no cambia cómo decide: hacen falta muchas más operaciones para aprender algo que no sea suerte." : "Sigue reglas fijas. Apunta cómo le va, pero no cambia por ello."}</p>
        {total.trades > 0 && <p className="text-soft">Con estas reglas lleva {total.trades} {total.trades === 1 ? "operación cerrada" : "operaciones cerradas"} y ha ganado en {total.wins}.{total.trades < 100 && " Con menos de 100, estas cifras pueden ser pura suerte."}</p>}
      </div>
      {total.trades > 0 && (
        <div className="overflow-x-auto border-t border-line">
          <table className="grid-table table-fixed">
            <thead><tr><th className="w-2/5" /><th className="num">Cerradas</th><th className="num">Aciertos</th><th className="num">Resultado</th></tr></thead>
            <tbody>
              {[...side, ...what].map((g) => (
                <tr key={g.name}>
                  <td className="whitespace-normal! text-soft">{g.name}</td><td className="num">{g.trades}</td><td className="num">{pct((g.wins / g.trades) * 100, false, 0)}</td>
                  <td className={cx("num font-medium", tone(g.pnl))}>{money(g.pnl, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function Past({ b }: { b: BotView }) {
  if (!b.past.length) return null;
  return (
    <Panel title="Intentos anteriores" flush>
      <ul className="max-h-96 overflow-y-auto">
        {b.past.map((a) => (
          <li key={a.attempt} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
            <span>
              <span className="block font-medium">Intento {a.attempt}{!a.same_rules && ", con las reglas de antes"}</span>
              <span className="text-xs text-faint">Ganó en {a.wins} de {a.trades} operaciones y pagó {money(a.costs)} de costes. Acabó el {shortDateTime(a.ended)}.</span>
            </span>
            <span className={cx("figures font-semibold", tone(a.pnl))}>{money(a.pnl, true)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function Bot({ b }: { b: BotView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Day b={b} />
        <Panel title="Lo que tiene abierto" flush><OpenTrades b={b} /></Panel>
        <ClosedTrades b={b} />
        <Learning b={b} />
        <Tested key={b.leverage} b={b} />
      </div>
      <div className="min-w-0 space-y-5">
        <Sees b={b} />
        <Past b={b} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <p className="text-xs text-faint">
          Todo es una simulación: no hay ningún exchange conectado. Paga un {pct(b.fee_pct, false)} de comisión sobre lo movido en criptomonedas y un 0,08 % en acciones, al abrir y al cerrar, y un {pct(b.funding_day_pct, false)} al día por mantener lo que apuesta al alza. Si se queda con {num(b.ruin, 0)} o menos, empieza otro intento. Los límites de pérdida se vigilan cada segundo, solo con el PC encendido y la aplicación en marcha.
        </p>
      </div>
    </div>
  );
}
