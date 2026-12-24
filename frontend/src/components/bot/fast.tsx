"use client";

import { useState } from "react";
import { Notebook, OpenTrades } from "@/components/bot/practice";
import { ClosedTrades, Day, Diary, NoLearning } from "@/components/bot/shared";
import { Button, Confirm, cx, Empty, Notice, Panel, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, shortDateTime, tone } from "@/lib/format";
import type { FastView } from "@/lib/types";

const REFRESH = ["fast"];
type Level = FastView["evidence"]["levels"][number];

const lasts = (l: Level) => (l.days < 2 ? `${num(l.days * 24, 0)} horas` : `${num(l.days, 0)} días`);

function Hero({ b }: { b: FastView }) {
  const [selling, setSelling] = useState(false);
  const save = useAction((enabled: boolean) => api("/bot/fast", { method: "PUT", body: { enabled, leverage: b.leverage } }), REFRESH);
  const stop = useAction(() => api("/bot/fast/stop", { method: "POST" }), REFRESH, () => setSelling(false));
  const restart = useAction(() => api("/bot/fast/restart", { method: "POST" }), REFRESH);
  const problem = save.error ?? restart.error;
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">Bot «rápido», intento {b.attempt}</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", b.enabled ? "text-up" : "text-soft")}>{b.enabled ? "Encendido" : "Apagado"}</p>
        </div>
        <Toggle checked={b.enabled} label="Encender el bot «rápido»" disabled={save.isPending} onChange={(v) => save.mutate(v)} />
      </div>
      <div className="figures mt-5 flex flex-wrap items-baseline justify-between gap-x-4">
        <span className="text-3xl font-semibold">{money(b.equity)} <span className="text-base font-normal text-soft">{b.currency}</span></span>
        <span className={cx("font-medium", tone(b.pnl) || "text-soft")}>{money(b.pnl, true)} ({pct((b.pnl / b.budget) * 100, true, 1)})</span>
      </div>
      <p className="mt-3 max-w-[75ch]">
        {b.enabled ? (b.headline ?? "Está juntando los precios de la última hora. Tarda un minuto.") : "Sigue los arreones del euro, la libra, el dólar australiano y el oro, al alza y a la baja, con mucho dinero prestado. Todo es ficticio."}
      </p>
      {b.enabled && <p className="mt-1 text-sm text-faint">{b.checked_at && <>Ha mirado el mercado {ago(b.checked_at)}. </>}Mira los precios y decide cada segundo.</p>}
      {!b.market_open && b.reopens && (
        <div className="mt-3">
          <Notice kind="info">
            El mercado mundial de divisas y oro está cerrado y abre el {shortDateTime(new Date(b.reopens * 1000).toISOString())}. Kraken sigue abierto, y el bot opera con sus precios. Ahora se mueven poco, así que puede pasar horas sin abrir nada.
          </Notice>
        </div>
      )}
      {problem && <div className="mt-3"><Notice kind="error">{problem.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Mueve ahora" value={money(b.moved)} sub={b.moved ? `${num(b.moved / Math.max(b.equity, 1), 0)} veces lo que tiene` : "Nada abierto"} />
        <Stat label="Le cierran todo" value={b.liquidation_drop_pct === null ? "Sin riesgo ahora" : pct(b.liquidation_drop_pct, false, 2)} sub={b.liquidation_drop_pct === null ? "Nada abierto" : "si todo va en contra a la vez"} />
        <Stat label="Lo que cobra el bróker" value={money(b.fees + b.funding)} sub="en este intento" />
        <Stat label="Operaciones" value={`${b.open.length} abiertas`} sub={`${b.lessons.total.trades} cerradas en total`} />
      </dl>
      <div className="mt-4 flex flex-wrap gap-3">
        {b.open.length > 0 && <Button small onClick={() => setSelling(true)}>Vender todo y apagar</Button>}
        {!b.enabled && !b.open.length && b.closed.length > 0 && <Button small busy={restart.isPending} onClick={() => restart.mutate(undefined)}>Empezar otro intento con {num(b.budget, 0)}</Button>}
      </div>
      <Confirm open={selling} title="Vender todo y apagar «rápido»" action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Cierra lo que tiene abierto al precio actual y lo apaga. Su cuaderno no se borra.</p>
      </Confirm>
    </section>
  );
}

function Levels({ b }: { b: FastView }) {
  const save = useAction((leverage: number) => api("/bot/fast", { method: "PUT", body: { enabled: b.enabled, leverage } }), REFRESH);
  const { evidence: e } = b, now = e.levels.find((l) => l.leverage === b.leverage)!;
  return (
    <Panel title="Apalancamiento">
      <div role="group" aria-label="Elige el apalancamiento" className="grid grid-cols-5 gap-2">
        {b.levels.map((l) => (
          <button
            key={l} type="button" aria-pressed={l === b.leverage} disabled={save.isPending} onClick={() => l !== b.leverage && save.mutate(l)}
            className={cx("figures min-h-11 rounded-xl border text-sm font-semibold transition-colors", l === b.leverage ? "border-brand bg-raised" : "border-line hover:bg-raised")}
          >
            x{l}
          </button>
        ))}
      </div>
      {save.error && <div className="mt-3"><Notice kind="error">{save.error.message}</Notice></div>}
      <p className="mt-3 text-sm text-soft">
        {b.leverage === b.levels[0]
          ? "Es el máximo que permite Europa a un particular: x30 en euro y libra, y x20 en dólar australiano y oro."
          : "Un bróker europeo no lo permite a un particular. Sirve para ver qué pasa."} El cambio vale para las operaciones nuevas.
      </p>
      <div className="mt-5 border-t border-line pt-4">
        <h3 className="font-medium">Cuánto duró una cuenta en las pruebas</h3>
        <p className="mt-2 text-sm">
          Con x{now.leverage}, la mitad de las cuentas de 500 bajó a {b.ruin} o menos en {lasts(now)}. De cada 100, {num(now.doubled, 0)} llegaron a doblar su dinero en algún momento.
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="grid-table table-fixed">
            <thead><tr><th>Nivel</th><th className="num">Duró</th><th className="num">Dobló</th><th className="num">Lo perdió</th></tr></thead>
            <tbody>
              {e.levels.map((l) => (
                <tr key={l.leverage} className={l.leverage === b.leverage ? "font-semibold" : "text-soft"}>
                  <td>x{l.leverage}</td><td className="num">{lasts(l)}</td><td className="num">{pct(l.doubled, false, 0)}</td><td className="num">{pct(l.lost, false, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-sm text-soft">
          Acertó {e.wins} de cada 100 operaciones, y no ganó dinero con ningún nivel. Son {e.accounts} cuentas empezadas en días distintos de febrero a mayo de 2026, con precios de cada segundo que no se usaron para elegir cómo entra. Con x30, el resto seguía perdiendo al acabarse los datos.
        </p>
      </div>
    </Panel>
  );
}

function Seeing({ b }: { b: FastView }) {
  return (
    <Panel title="Qué ve ahora mismo" flush>
      {!b.readings.length ? <Empty>{b.enabled ? "Está juntando precios." : "Enciéndelo para ver qué opina de cada uno."}</Empty> : (
        <ul>
          {b.readings.map((r) => (
            <li key={r.symbol} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-medium">{r.name}</span>
                <span className={cx("figures", r.action === "none" ? "text-faint" : r.checks.length < 2 ? "text-soft" : r.side > 0 ? "text-up" : "text-down")}>
                  {r.action === "none" ? "Faltan datos" : `${r.side > 0 ? "Al alza" : "A la baja"}, ${r.checks.length} de 3`}
                </span>
              </div>
              <p className="mt-1 text-soft">{[...r.checks, r.text].join(" ")}</p>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function Attempts({ b }: { b: FastView }) {
  return (
    <Panel title="Intentos" aside={`Va por el ${b.attempt}`} flush>
      {!b.attempts.length ? <Empty>Este es el primero. Si se queda con {num(b.ruin, 0)} o menos, empieza otro con {num(b.budget, 0)} nuevos.</Empty> : (
        <ul className="max-h-96 overflow-y-auto">
          {b.attempts.map((a) => (
            <li key={a.number} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <span>
                <span className="block font-medium">Intento {a.number}, con x{a.leverage}: duró {a.lasted}</span>
                <span className="text-xs text-faint">{a.result === "manual" && "Lo paraste tú. "}Ganó {a.wins} de {a.trades} operaciones. Llegó a tener {money(a.best)}. Acabó el {shortDateTime(a.ended)}.</span>
              </span>
              <span className={cx("figures font-semibold", tone(a.final - b.budget))}>{money(a.final)}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export function Fast({ b }: { b: FastView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Day b={b} />
        <Panel title="Lo que tiene abierto" flush><OpenTrades b={b} /></Panel>
        <ClosedTrades b={b} />
        <NoLearning>Apunta en su cuaderno cómo le sale cada operación, pero todavía no cambia nada por ello: entra y sale siempre con las mismas reglas.</NoLearning>
        <Seeing b={b} />
        <Notebook groups={b.lessons} />
      </div>
      <div className="min-w-0 space-y-5">
        <Levels b={b} />
        <Attempts b={b} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <p className="text-xs text-faint">
          Todo es una simulación: no hay ningún bróker conectado. Entra cuando el precio da un arreón y cierra ganando, perdiendo o a los 15 minutos. Pone el 60 % de su dinero si cumple 2 de 3 condiciones y el 95 % si cumple las 3; en las pruebas, las de 3 no salieron mejor. Abrir y cerrar cuesta como poco {b.spreads.map((s) => `un ${pct(s.pct, false, 3)} en ${s.name.toLowerCase()}`).join(", ")}, y más si en Kraken la diferencia entre compra y venta es mayor. El oro sigue el precio de PAX Gold. Si pierde la mitad de lo que tiene puesto, el bróker le cierra todo. Solo funciona con el PC encendido y la aplicación en marcha.
        </p>
      </div>
    </div>
  );
}
