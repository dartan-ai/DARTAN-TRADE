"use client";

import { useEffect, useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Hero, OpenTrades, REFRESH } from "@/components/bot/hero";
import { ClosedTrades, Day, Diary } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, cx, Empty, Notice, Panel, Stat } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, money, num, pct, shortDateTime, tone } from "@/lib/format";
import type { TurboView } from "@/lib/types";

const lasts = (seconds: number) =>
  seconds < 120 ? `${Math.max(1, Math.round(seconds))} s` : seconds < 7200 ? `${num(seconds / 60, 0)} min` : seconds < 172800 ? `${num(seconds / 3600, 0)} h` : `${num(seconds / 86400, 0)} días`;

function Left({ until }: { until: number }) {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(id);
  }, []);
  return <>Como mucho le queda {lasts(Math.max(0, until - now))}</>;
}

function Watching({ b }: { b: TurboView }) {
  return (
    <Panel title="Qué está mirando" aside={b.checked_at !== null ? `Ha mirado ${ago(b.checked_at)}` : undefined} flush>
      {!b.sees.length ? <Empty>{b.enabled ? "Está cargando precios." : "Enciéndelo para ver qué mira."}</Empty> : (
        <ul>
          {b.sees.map((r) => (
            <li key={r.symbol} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <div className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2"><AssetName symbol={r.symbol} short /><span className="text-faint">{r.name}</span></span>
                <span className="figures text-right">{r.price !== null && <LivePrice symbol={r.symbol} fallback={r.price} />}</span>
              </div>
              {r.strength_pct !== null && (
                <div role="progressbar" aria-label={`Cuánto le falta a ${r.name} para entrar`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(r.strength_pct)} className="mt-2 h-2 overflow-hidden rounded-full bg-raised">
                  <span className={cx("block h-full rounded-full transition-[width]", r.side > 0 ? "bg-up" : "bg-down")} style={{ width: `${r.strength_pct}%` }} />
                </div>
              )}
              <p className="mt-1.5 text-soft">{r.text}</p>
            </li>
          ))}
        </ul>
      )}
      <p className="border-t border-line px-4 py-3 text-xs text-faint lg:px-5">Cuando una barra se llena, entra. Verde es que sube y rojo que baja: apuesta a que sigue igual.</p>
    </Panel>
  );
}

function Attempts({ b }: { b: TurboView }) {
  const { attempts, reached, put, got, best } = b.totals;
  return (
    <Panel title="Todos sus intentos" aside={`Va por el ${b.attempt}`} flush>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 p-4 md:grid-cols-4 lg:px-5">
        <Stat label="Terminados" value={num(attempts, 0)} sub={best ? `Lo máximo: ${money(best)}` : "Va por el primero"} />
        <Stat label={`Llegaron a ${num(b.goal ?? 0, 0)}`} value={num(reached, 0)} sub={attempts ? `${num((reached / attempts) * 100, 0)} de cada 100` : "Todavía ninguno"} />
        <Stat label="Puesto en total" value={money(put)} sub="500 por intento" />
        <Stat label="Le ha quedado" value={money(got)} sub={<span className={tone(got - put)}>{money(got - put, true)}</span>} />
      </dl>
      {b.attempts.length > 0 && (
        <ul className="max-h-96 overflow-y-auto border-t border-line">
          {b.attempts.map((a) => (
            <li key={a.number} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <span>
                <span className="block font-medium">Intento {a.number}: {a.result === "goal" ? "llegó a la meta" : a.result === "ruin" ? "lo perdió" : "lo paraste tú"} en {lasts(a.seconds)}</span>
                <span className="text-xs text-faint">x{a.leverage}, {a.plays} {a.plays === 1 ? "jugada" : "jugadas"} y {a.trades} {a.trades === 1 ? "operación" : "operaciones"}. Llegó a tener {money(a.best)}. {shortDateTime(a.ended)}</span>
              </span>
              <span className={cx("figures font-semibold", tone(a.final - b.budget))}>{money(a.final)}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function Levels({ b }: { b: TurboView }) {
  const save = useAction((leverage: number) => api("/bot/turbo", { method: "PUT", body: { enabled: b.enabled, leverage } }), REFRESH);
  const now = b.tested.levels.find((l) => l.leverage === b.leverage)!;
  return (
    <Panel title="Apalancamiento">
      <div role="group" aria-label="Elige el apalancamiento" className="grid grid-cols-4 gap-2">
        {b.levels.map((l) => (
          <Button key={l} aria-pressed={l === b.leverage} disabled={save.isPending} className={l === b.leverage ? "border-brand! text-brand" : undefined} onClick={() => l !== b.leverage && save.mutate(l)}>x{l}</Button>
        ))}
      </div>
      {save.error && <div className="mt-3"><Notice kind="error">{save.error.message}</Notice></div>}
      <p className="mt-3 text-sm text-soft">El cambio vale para las jugadas nuevas. Un bróker europeo solo permite x30 a un particular; x500 lo dan algunos de fuera.</p>
      <h3 className="mt-5 border-t border-line pt-4 font-medium">Qué pasó con precios de 2026</h3>
      <p className="mt-2 text-sm">Con x{now.leverage}, llegaron a 4.000 {num(now.reached_pct, 0)} de cada 100 intentos{now.leverage < 200 && ", aunque son pocos para fiarse"}. De media, de cada 500 puestos quedaron {num(now.mean_final, 0)}.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="grid-table table-fixed">
          <thead><tr><th>Nivel</th><th className="num whitespace-normal!">Intentos</th><th className="num whitespace-normal!">Llegan a 4.000</th><th className="num whitespace-normal!">Duran</th><th className="num whitespace-normal!">Quedan de 500</th></tr></thead>
          <tbody>
            {b.tested.levels.map((l) => (
              <tr key={l.leverage} className={l.leverage === b.leverage ? "font-semibold" : "text-soft"}>
                <td>x{l.leverage}</td><td className="num">{num(l.attempts, 0)}</td><td className="num">{pct(l.reached_pct, false, 0)}</td><td className="num">{lasts(l.minutes * 60)}</td><td className="num">{num(l.mean_final, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-soft">Son {b.tested.days} días de 2026 al azar de Bitcoin, Ethereum y Solana, segundo a segundo. En euro, libra, dólar australiano y oro salió parecido con x500: {num(b.tested.levels.at(-1)!.fx_reached_pct, 0)} de cada 100.</p>
    </Panel>
  );
}

export function Turbo({ b }: { b: TurboView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Panel title="La jugada" aside={b.until !== null ? <Left until={b.until} /> : undefined} flush><OpenTrades b={b} /></Panel>
        <Attempts b={b} />
        <Day b={b} />
        <ClosedTrades b={b} />
      </div>
      <div className="min-w-0 space-y-5">
        <Watching b={b} />
        <Levels b={b} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <p className="text-xs text-faint">
          Todo es una simulación: no hay ningún bróker conectado. Paga la diferencia entre compra y venta, como poco un 0,02 % en Bitcoin y un 0,01 % en oro. Si pierde la mitad de la garantía, el bróker le cierra todo. Con {num(b.ruin, 0)} o menos acaba el intento y empieza otro solo. Funciona con el PC encendido.
        </p>
      </div>
    </div>
  );
}
