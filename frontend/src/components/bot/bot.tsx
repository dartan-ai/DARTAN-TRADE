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
