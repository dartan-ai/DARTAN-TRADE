"use client";

import { useState } from "react";
import { Notebook, OpenTrades, Watching } from "@/components/bot/practice";
import { ClosedTrades, Day, Diary } from "@/components/bot/shared";
import { Button, Confirm, cx, Empty, Notice, Panel, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, shortDateTime, tone } from "@/lib/format";
import type { GoalView } from "@/lib/types";

const REFRESH = ["goal"];
const ENDED = { goal: "Llegó a su objetivo", ruin: "Se quedó casi sin nada", manual: "Lo paraste tú" };

function Progress({ b }: { b: GoalView }) {
  const at = (v: number) => Math.min(100, Math.max(0, (v / b.goal) * 100));
  return (
    <div className="mt-5">
      <div className="figures flex flex-wrap items-baseline justify-between gap-x-4">
        <span className="text-3xl font-semibold">{money(b.equity)} <span className="text-base font-normal text-soft">{b.currency}</span></span>
        <span className={cx("font-medium", tone(b.pnl) || "text-soft")}>{money(b.pnl, true)} ({pct((b.pnl / b.budget) * 100, true, 1)})</span>
      </div>
      <div
        role="progressbar" aria-label="Avance hacia el objetivo" aria-valuemin={0} aria-valuemax={b.goal} aria-valuenow={Math.round(Math.max(0, b.equity))}
        className="relative mt-3 h-4 overflow-hidden rounded-full bg-raised"
      >
        <span className={cx("absolute inset-y-0 left-0 rounded-full", b.equity >= b.budget ? "bg-up" : "bg-down")} style={{ width: `${at(b.equity)}%` }} />
        <span className="absolute inset-y-0 w-0.5 bg-ink" style={{ left: `${at(b.budget)}%` }} />
      </div>
      <div className="figures mt-1.5 flex justify-between text-xs text-faint">
        <span>La raya es su punto de partida: {num(b.budget, 0)}</span><span>Objetivo: {num(b.goal, 0)}</span>
      </div>
      <p className="mt-2 text-sm text-soft">
        {b.reached ? "Ha llegado a su objetivo." : `Le faltan ${money(b.goal - b.equity)}. Lo máximo que ha tenido en este intento son ${money(b.best)}.`}
      </p>
    </div>
  );
}

function Hero({ b }: { b: GoalView }) {
  const [selling, setSelling] = useState(false);
  const save = useAction((enabled: boolean) => api("/bot/goal", { method: "PUT", body: { enabled } }), REFRESH);
  const stop = useAction(() => api("/bot/goal/stop", { method: "POST" }), REFRESH, () => setSelling(false));
  const restart = useAction(() => api("/bot/goal/restart", { method: "POST" }), REFRESH);
  const problem = save.error ?? restart.error;
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">Bot «objetivo grande», intento {b.reached ? b.attempts.length : b.attempt}</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", b.reached || b.enabled ? "text-up" : "text-soft")}>{b.reached ? "Objetivo conseguido" : b.enabled ? "Encendido" : "Apagado"}</p>
        </div>
        {!b.reached && <Toggle checked={b.enabled} label="Encender el bot «objetivo grande»" disabled={save.isPending} onChange={(v) => save.mutate(v)} />}
      </div>
      <Progress b={b} />
      <p className="mt-4 max-w-[75ch]">
        {b.enabled || b.reached ? (b.headline ?? "Está haciendo su primera revisión. Puede tardar un par de minutos.") : `Apuesta fuerte, al alza y a la baja, para intentar pasar de ${num(b.budget, 0)} a ${num(b.goal, 0)}. Todo con dinero ficticio.`}
      </p>
      {b.enabled && <p className="mt-1 text-sm text-faint">{b.checked_at && <>Ha mirado el mercado {ago(b.checked_at)}. </>}Decide cada segundo, sin esperar a ninguna hora.</p>}
      {problem && <div className="mt-3"><Notice kind="error">{problem.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Mueve ahora" value={money(b.moved)} sub={b.moved ? `${num(b.moved / Math.max(b.equity, 1), 1)} veces lo que tiene` : "Nada abierto"} />
        <Stat label="Lo perdería todo" value={b.liquidation_drop_pct === null ? "Sin riesgo ahora" : pct(b.liquidation_drop_pct, false, 1)} sub={b.liquidation_drop_pct === null ? "Nada abierto" : "si todo va en contra a la vez"} />
        <Stat label="Comisiones e intereses" value={money(b.fees + b.funding)} sub="en este intento" />
        <Stat label="Operaciones" value={`${b.open.length} abiertas`} sub={`${b.lessons.total.trades} cerradas en total`} />
      </dl>
      <div className="mt-4 flex flex-wrap gap-3">
        {b.open.length > 0 && <Button small onClick={() => setSelling(true)}>Vender todo y apagar</Button>}
        {!b.enabled && !b.open.length && (b.reached || b.closed.length > 0) && <Button small busy={restart.isPending} onClick={() => restart.mutate(undefined)}>Empezar otro intento con {num(b.budget, 0)}</Button>}
      </div>
      <Confirm open={selling} title="Vender todo y apagar «objetivo grande»" action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Cierra sus {b.open.length} operaciones al precio actual y lo apaga. Lo que ha aprendido no se borra.</p>
      </Confirm>
    </section>
  );
}

function Learned({ b }: { b: GoalView }) {
  return (
    <Panel title="Qué ha aprendido" flush>
      <div className="space-y-2 border-b border-line p-4 lg:px-5">
        <p className="text-sm text-soft">Ahora, para entrar, pide:</p>
        <p className="font-semibold">{b.way}.</p>
        <p className="text-sm text-soft">
          Vale para las {b.markets > 0 ? `12 criptomonedas y para ${b.markets} acciones, fondos y metales. En estos últimos, el S&P 500 hace el papel de Bitcoin` : "criptomonedas"}. {b.changes.length === 0 ? "Todavía no ha cambiado su forma de entrar." : `La ha cambiado ${b.changes.length} ${b.changes.length === 1 ? "vez" : "veces"}.`} Cada 4 horas la compara con otras 17 usando los últimos 90 días de precios de las criptomonedas. De las acciones todavía no hay historia suficiente en Kraken para repasarlas aparte. Solo la cambia si otra gana dos veces seguidas y con operaciones suficientes. Además hace hasta 2 apuestas de prueba, a mitad de tamaño, donde esa forma no entraría.
        </p>
        <p className="text-sm text-soft">No te fíes mucho de estos cambios. En las pruebas de 2021 a 2026, aprender así dio casi lo mismo que no aprender. También se probaron otras formas, una con IA, y ninguna fue mejor en todos los periodos.</p>
        {b.review && <p className="text-sm"><span className="text-soft">Último repaso, {shortDateTime(b.review.at)}: </span>{b.review.text}</p>}
      </div>
      <h3 className="px-4 pt-4 font-medium lg:px-5">Qué apunta de cada operación</h3>
      {!b.learned.length ? <Empty>Cuando cierre la primera, aquí verás qué apunta y si cambia algo en la siguiente.</Empty> : (
        <ul className="max-h-96 overflow-y-auto">
          {b.learned.map((l, i) => (
            <li key={`${l.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <p>{l.text}</p>
              <p className="mt-0.5 text-xs text-faint">{shortDateTime(l.at)}</p>
            </li>
          ))}
        </ul>
      )}
      {b.changes.length > 0 && (
        <>
          <h3 className="border-t border-line px-4 pt-4 font-medium lg:px-5">Qué ha cambiado</h3>
          <ul className="max-h-72 overflow-y-auto">
            {b.changes.map((c) => <li key={c.at} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5"><p>{c.text}</p><p className="mt-0.5 text-xs text-faint">{shortDateTime(c.at)}</p></li>)}
          </ul>
        </>
      )}
      {b.review && (
        <details className="border-t border-line">
          <summary className="min-h-12 px-4 py-3 text-sm font-medium lg:px-5">Ver las 18 formas que ha comparado</summary>
          <p className="px-4 pb-3 text-sm text-soft lg:px-5">En qué se habrían convertido {num(b.budget, 0)} con cada una. Elige con los 60 primeros días y comprueba con los 30 últimos.</p>
          <div className="overflow-x-auto border-t border-line">
            <table className="grid-table table-fixed">
              <thead><tr><th className="w-1/2">Forma de entrar</th><th className="num">60 días</th><th className="num">30 días</th></tr></thead>
              <tbody>
                {b.review.rows.map((r) => (
                  <tr key={r.way}>
                    <td className={cx("whitespace-normal!", r.current ? "font-semibold" : "text-soft")}>{r.way}{r.current && " (la suya)"}</td>
                    <td className="num">{num(r.first, 0)}</td><td className="num">{num(r.last, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </Panel>
  );
}

function Odds({ b }: { b: GoalView }) {
  const { periods, groups } = b.evidence;
  const now = periods[periods.length - 1]!;
  const bars = [
    { label: `Llegó a ${num(b.goal, 0)}`, v: now.reach, cls: "bg-up" },
    { label: `Se quedó en ${num(b.ruin, 0)} o menos`, v: now.ruin, cls: "bg-down" },
    { label: "Ni una cosa ni la otra en un año", v: 100 - now.reach - now.ruin, cls: "bg-faint" },
  ];
  return (
    <Panel title="Cuántas veces lo consiguió en las pruebas">
      <p className="text-sm text-soft">De cada 100 intentos empezados en 2024 y 2025, con precios que no se usaron para elegir cómo apuesta:</p>
      <ul className="mt-4 space-y-3">
        {bars.map((x) => (
          <li key={x.label}>
            <div className="flex justify-between gap-3 text-sm"><span>{x.label}</span><span className="figures font-semibold">{x.v}</span></div>
            <div className="mt-1 h-2 rounded-full bg-raised"><div className={cx("h-2 rounded-full", x.cls)} style={{ width: `${x.v}%` }} /></div>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-sm text-soft">
        Los que llegaron tardaron unos {now.days} días. En {periods.slice(0, -1).map((p) => `${p.name} llegó ${p.reach} de cada 100 y lo perdió casi todo ${p.ruin}`).join("; en ")}. Son pruebas con {groups} grupos de 12 criptomonedas y 12 acciones o fondos. Solo con criptomonedas llegó 9 desde 2024: añadir acciones reparte más, pero no ha demostrado que gane más. Se hicieron decidiendo cada 4 horas; ahora decide cada segundo y paga más comisiones. Lo normal es que pierda.
      </p>
    </Panel>
  );
}

function Attempts({ b }: { b: GoalView }) {
  return (
    <Panel title="Intentos" aside={b.reached ? undefined : `Va por el ${b.attempt}`} flush>
      {!b.attempts.length ? <Empty>Este es el primero. Si se queda con {num(b.ruin, 0)} o menos, empieza otro con {num(b.budget, 0)} nuevos y lo aprendido.</Empty> : (
        <ul className="max-h-96 overflow-y-auto">
          {b.attempts.map((a) => (
            <li key={a.number} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <span>
                <span className="block font-medium">Intento {a.number}: {ENDED[a.result].toLowerCase()}</span>
                <span className="text-xs text-faint">{a.trades} operaciones. Llegó a tener {money(a.best)}. Acabó el {shortDateTime(a.ended)}.</span>
              </span>
              <span className={cx("figures font-semibold", tone(a.final - b.budget))}>{money(a.final)}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export function Goal({ b }: { b: GoalView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Day b={b} />
        <Panel title="Lo que tiene abierto" flush><OpenTrades b={b} /></Panel>
        <ClosedTrades b={b} />
        <Learned b={b} />
        <Notebook groups={b.lessons} />
      </div>
      <div className="min-w-0 space-y-5">
        <Odds b={b} />
        <Attempts b={b} />
        <Watching b={b} title="Qué vio en la última revisión" needed={Number(b.way[0])} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <p className="text-xs text-faint">Todo es una simulación: no hay ningún exchange conectado. Decide cada segundo, mueve hasta 5 veces lo que tiene, y hasta 6,7 con las apuestas de prueba, y no tiene tope de pérdida diaria. Paga un {pct(b.fee_pct, false)} de comisión sobre lo movido al abrir y al cerrar, y un {pct(b.fee_tokens_pct, false)} en acciones, fondos y metales, que solo puede abrir y cerrar con la bolsa abierta: si el precio salta mientras está cerrada, puede perder más de lo que marca su límite. Los límites de pérdida se vigilan cada segundo, solo mientras el PC está encendido con la aplicación en marcha.</p>
      </div>
    </div>
  );
}
