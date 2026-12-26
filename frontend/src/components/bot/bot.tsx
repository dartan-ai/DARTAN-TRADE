"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Hero, OpenTrades, REFRESH } from "@/components/bot/hero";
import { ClosedTrades, Day, Diary } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, cx, Empty, Notice, Panel } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, shortDateTime, tone } from "@/lib/format";
import type { BotView, TestedPeriod } from "@/lib/types";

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
                      {r.held ? "Abierta" : b.kind === "trend" ? (r.count === null ? "Esperando" : `${r.count} de ${r.of} suben`) : r.expected_pct === null ? "Nada claro" : `${r.side > 0 ? "Al alza" : "A la baja"}: ${pct(r.expected_pct, true, 2)}`}
                    </span>
                    {r.price !== null && <span className="block text-xs text-faint"><LivePrice symbol={r.symbol} fallback={r.price} /></span>}
                  </span>
                </summary>
                <div className="space-y-2 px-4 pb-4 text-sm lg:px-5">
                  <p>{r.text}</p>
                  {r.learned_pct !== null && Math.abs(r.learned_pct) >= 0.005 && (
                    <p className="text-soft">
                      {b.kind === "trend"
                        ? `Por lo que ha aprendido, pone aquí un ${pct(Math.abs(r.learned_pct), false, 0)} ${r.learned_pct > 0 ? "más" : "menos"} de dinero de lo normal.`
                        : `La IA calcula ${pct(r.expected_pct! - r.learned_pct, true, 2)}. Lo que ha aprendido de sus operaciones lo cambia a ${pct(r.expected_pct!, true, 2)}.`}
                    </p>
                  )}
                  {r.checks.length > 0 && <ul className="list-disc space-y-1 pl-5 text-soft">{r.checks.map((c) => <li key={c}>{c}</li>)}</ul>}
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      <p className="border-t border-line px-4 py-3 text-xs text-faint lg:px-5">
        {b.kind === "ai" ? `El porcentaje es lo que espera ganar o perder de media en ocasiones parecidas, después de costes y sin dinero prestado, ya corregido con lo que ha aprendido. Decide con el precio de cada segundo y velas de ${b.pace}.` : "Cuantos más periodos suben, más compra. Decide con el precio de cada segundo y velas de una hora."}
      </p>
    </Panel>
  );
}

function Tested({ b }: { b: BotView }) {
  const [picked, setPicked] = useState(b.leverage);
  const save = useAction((leverage: number) => api(`/bot/${b.id}`, { method: "PUT", body: { enabled: b.enabled, leverage } }), REFRESH);
  const periods = (b.tested.levels.find((l) => l.leverage === picked) ?? b.tested.levels[0]!).periods;
  const rows: [string, (p: TestedPeriod) => string][] = [
    ["Operaciones cerradas al día", (p) => num(p.trades_day, 0)],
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
      <p className="p-4 text-sm text-soft lg:px-5">{num(b.tested.accounts, 0)} cuentas de prueba de 500, empezadas en días distintos y seguidas durante tres meses o hasta donde hay precios. Con comisiones y aprendiendo de cada operación, igual que ahora.</p>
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
            <p className="font-medium text-ink">Operar tanto pierde dinero en casi todas las pruebas, porque cada operación paga comisión. Está así para que practique y aprenda, con dinero ficticio.</p>
            <p>En cada fecha, la IA solo había aprendido con precios anteriores. Aprender de sus propias operaciones le ayuda, sobre todo, a dejar de repetir lo que le sale mal.</p>
          </>
        ) : (
          <p>Solo se ha podido probar con el oro, porque no hay bastantes precios de cada hora de las acciones. Quien compró oro el primer día y no lo tocó ganó más.</p>
        )}
      </div>
    </Panel>
  );
}

function Learning({ b }: { b: BotView }) {
  const { trades, wins, groups, log } = b.learned, ai = b.kind === "ai";
  return (
    <Panel title="Qué ha aprendido y qué ha cambiado" aside={trades > 0 ? `${trades} ${trades === 1 ? "operación" : "operaciones"}, ganó en ${wins}` : undefined} flush>
      <p className="max-w-[80ch] p-4 text-sm lg:px-5">
        {ai
          ? "Cada vez que cierra una operación compara lo que esperaba con lo que ha pasado. Si le ha ido peor, la próxima vez espera menos de esa moneda, la deja para el final y, si espera perder demasiado, pone solo la cuarta parte. Si le ha ido mejor, la elige antes. Lo reciente cuenta más, y no lo olvida al empezar otro intento."
          : "Cada vez que vende apunta cómo le ha ido con ese activo. Si gana, la próxima vez pone más dinero en él. Si pierde, pone menos. No lo olvida al empezar otro intento."}
      </p>
      {!trades ? <Empty>Todavía no ha cerrado ninguna. Aquí verás qué cambia con la primera.</Empty> : (
        <>
          <ul className="max-h-72 overflow-y-auto border-t border-line" aria-label="Lo último que ha aprendido">
            {log.map((l, i) => (
              <li key={`${l.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5"><p>{l.text}</p><p className="mt-0.5 text-xs text-faint">{shortDateTime(l.at)}</p></li>
            ))}
          </ul>
          <div className="max-h-96 overflow-auto border-t border-line">
            <table className="grid-table table-fixed">
              <thead><tr><th className="w-2/5 whitespace-normal!">En qué</th><th className="num whitespace-normal!">Ganó en</th><th className="num whitespace-normal!">Resultado</th><th className="num whitespace-normal!">{ai ? "Ahora espera" : "Ahora pone"}</th></tr></thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.name}>
                    <td className="whitespace-normal! text-soft">{g.name}</td><td className="num">{g.wins} de {g.trades}</td>
                    <td className={cx("num", tone(g.pnl))}>{money(g.pnl, true)}</td><td className={cx("num font-medium", tone(g.change_pct))}>{pct(g.change_pct, true, ai ? 2 : 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {trades < 100 && <p className="border-t border-line px-4 py-3 text-xs text-faint lg:px-5">Con menos de 100 operaciones, parte de lo aprendido puede ser suerte. Por eso al principio cambia poco.</p>}
        </>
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
        <Learning b={b} />
        <ClosedTrades b={b} />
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
