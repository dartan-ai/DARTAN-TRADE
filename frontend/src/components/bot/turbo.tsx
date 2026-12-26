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

function Kept({ b }: { b: TurboView }) {
  const put = b.totals.put + b.budget, back = b.totals.got + b.taken + b.equity;
  return (
    <Panel title="Dinero retirado">
      <p className="figures text-3xl font-semibold">{money(b.safe)} <span className="text-base font-normal text-soft">{b.currency}</span></p>
      <p className="mt-2 max-w-[75ch] text-sm text-soft">Está guardado y el bot no lo vuelve a jugar. Es dinero ficticio, como todo lo demás.</p>
      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-3">
        <Stat label="Ha puesto" value={money(put)} sub={`${num(b.budget, 0)} en cada uno de sus ${num(b.attempt, 0)} intentos`} />
        <Stat label="Tiene en total" value={money(back)} sub="lo retirado, lo que juega y los restos" />
        <Stat label="Va" value={<span className={tone(back - put)}>{money(back - put, true)}</span>} sub={`vuelven ${num((back / put) * 100, 0)} de cada 100 puestos`} />
      </dl>
    </Panel>
  );
}

function Attempts({ b }: { b: TurboView }) {
  const { attempts, reached, put, got } = b.totals;
  return (
    <Panel title="Todos sus intentos" aside={`Va por el ${b.attempt}`} flush>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 p-4 md:grid-cols-4 lg:px-5">
        <Stat label="Terminados" value={num(attempts, 0)} sub={attempts ? "sin contar el de ahora" : "Va por el primero"} />
        <Stat label="Acabaron ganando" value={num(reached, 0)} sub={attempts ? `${num((reached / attempts) * 100, 0)} de cada 100` : "Todavía ninguno"} />
        <Stat label="Puesto en total" value={money(put)} sub="500 por intento" />
        <Stat label="Han vuelto" value={money(got)} sub={<span className={tone(got - put)}>{money(got - put, true)}</span>} />
      </dl>
      {b.attempts.length > 0 && (
        <ul className="max-h-96 overflow-y-auto border-t border-line">
          {b.attempts.map((a) => (
            <li key={a.number} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
              <span>
                <span className="block font-medium">Intento {a.number}: {a.final > b.budget ? "acabó ganando" : a.result === "manual" ? "lo paraste tú" : "lo perdió"} en {lasts(a.seconds)}</span>
                <span className="text-xs text-faint">x{a.leverage}, {a.plays} {a.plays === 1 ? "jugada" : "jugadas"} y {a.trades} {a.trades === 1 ? "operación" : "operaciones"}. {a.taken ? `Retiró ${money(a.taken)}.` : `Llegó a tener ${money(a.best)}.`} {shortDateTime(a.ended)}</span>
              </span>
              <span className={cx("figures font-semibold", tone(a.final - b.budget))}>{money(a.final)}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function Learning({ b }: { b: TurboView }) {
  const { trades, wins, groups, log } = b.learned;
  return (
    <Panel title="Qué ha aprendido y qué ha cambiado" aside={trades > 0 ? `${trades} ${trades === 1 ? "jugada" : "jugadas"}, ganó en ${wins}` : undefined} flush>
      <p className="max-w-[80ch] p-4 text-sm lg:px-5">Cada jugada que cierra cambia cuánto se fía de ese activo. Si uno le sale claramente peor que otro, deja pasar casi todos sus arreones y solo juega uno de cada cinco, para ver si mejora. No lo olvida al empezar otro intento.</p>
      {!trades ? <Empty>Todavía no ha cerrado ninguna jugada.</Empty> : (
        <>
          <div className="overflow-x-auto border-t border-line">
            <table className="grid-table table-fixed">
              <thead><tr><th className="w-1/4">En qué</th><th className="num whitespace-normal!">Ganó en</th><th className="num whitespace-normal!">Resultado</th><th className="num whitespace-normal!">Frente al mejor, por cada 100</th><th className="num whitespace-normal!">Ahora juega</th></tr></thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.name}>
                    <td className="whitespace-normal! text-soft">{g.name}</td><td className="num">{g.wins} de {g.trades}</td><td className={cx("num", tone(g.pnl))}>{money(g.pnl, true)}</td>
                    <td className={cx("num font-medium", tone(g.change_pct))}>{Math.round(g.change_pct) === 0 ? "Igual" : num(g.change_pct, 0)}</td><td className="num whitespace-normal!">{g.avoided ? "Uno de cada 5" : "Todos"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="max-h-72 overflow-y-auto border-t border-line" aria-label="Lo último que ha aprendido">
            {log.map((l, i) => <li key={`${l.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5"><p>{l.text}</p><p className="mt-0.5 text-xs text-faint">{shortDateTime(l.at)}</p></li>)}
          </ul>
        </>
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
      <p className="mt-2 text-sm">Con x{now.leverage} y retirando lo ganado, acabaron ganando {num(now.ahead_pct, 0)} de cada 100 intentos{now.leverage < 200 && ", aunque son pocos para fiarse"}. De media, de cada 500 puestos volvieron {num(now.mean_back, 0)}: todavía pierde.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="grid-table table-fixed">
          <thead><tr><th>Nivel</th><th className="num whitespace-normal!">Intentos</th><th className="num whitespace-normal!">Acaban ganando</th><th className="num whitespace-normal!">Duran</th><th className="num whitespace-normal!">Vuelven de 500</th></tr></thead>
          <tbody>
            {b.tested.levels.map((l) => (
              <tr key={l.leverage} className={l.leverage === b.leverage ? "font-semibold" : "text-soft"}>
                <td>x{l.leverage}</td><td className="num">{num(l.attempts, 0)}</td><td className="num">{pct(l.ahead_pct, false, 0)}</td><td className="num">{lasts(l.minutes * 60)}</td><td className="num">{num(l.mean_back, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-soft">Son {b.tested.days} días de 2026 al azar de Bitcoin, Ethereum y Solana, segundo a segundo.</p>
    </Panel>
  );
}

export function Turbo({ b }: { b: TurboView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Panel title="La jugada" aside={b.until !== null ? <Left until={b.until} /> : undefined} flush><OpenTrades b={b} /></Panel>
        <Kept b={b} />
        <Attempts b={b} />
        <Learning b={b} />
        <Day b={b} />
        <ClosedTrades b={b} />
      </div>
      <div className="min-w-0 space-y-5">
        <Watching b={b} />
        <Levels b={b} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <p className="text-xs text-faint">
          Todo es una simulación: no hay ningún bróker conectado. Paga la diferencia entre compra y venta, como poco un 0,02 % en Bitcoin y un 0,01 % en oro. Si pierde la mitad de la garantía, el bróker le cierra todo. Con {num(b.ruin, 0)} o menos acaba el intento y empieza otro solo, con otros {num(b.budget, 0)}. Funciona con el PC encendido.
        </p>
      </div>
    </div>
  );
}
