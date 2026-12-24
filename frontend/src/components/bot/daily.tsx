"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Diary, Option, Side, Watching } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, Confirm, cx, Empty, Field, Notice, Panel, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, dateTime, editable, money, num, parseDecimal, pct, price, shortDateTime, tone } from "@/lib/format";
import type { DailyView } from "@/lib/types";

const REFRESH = ["bot", "leverage", "kinds", "rules"];
type Change = Partial<Pick<DailyView, "enabled" | "budget" | "daily_loss_pct" | "leverage" | "minute" | "both">>;
type Level = DailyView["evidence"]["levels"][number]["both"]["own"];

const boosted = (b: DailyView) => b.levels.length > 1;
const url = (b: DailyView, action = "") => (boosted(b) ? "/bot/leverage" : "/bot") + action;
/** Lo que dieron las pruebas con la configuración que tiene ahora. */
const tested = (b: DailyView, both = b.both) => b.evidence.levels.filter((l) => b.levels.includes(l.leverage)).map((l) => ({ leverage: l.leverage, ...l[both ? "both" : "up"] }));

function useSave(b: DailyView, done?: () => void) {
  const { enabled, budget, daily_loss_pct, leverage, minute, both } = b;
  return useAction((v: Change) => api(url(b), { method: "PUT", body: { enabled, budget, daily_loss_pct, leverage, minute, both, ...v } }), REFRESH, done);
}

function Hero({ b }: { b: DailyView }) {
  const [asking, setAsking] = useState<"on" | "sell" | null>(null);
  const close = () => setAsking(null);
  const save = useSave(b, close);
  const stop = useAction(() => api(url(b, "/stop"), { method: "POST" }), REFRESH, close);
  const restart = useAction(() => api(url(b, "/restart"), { method: "POST" }), REFRESH);
  const state = b.liquidated ? "Liquidado" : !b.enabled ? "Apagado" : b.paused ? "Encendido, sin abrir más hasta mañana" : "Encendido";
  const level = tested(b).find((l) => l.leverage === b.leverage);
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">{boosted(b) ? `Bot apalancado x${b.leverage}` : "Bot sin apalancar"}</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", b.liquidated ? "text-down" : !b.enabled ? "text-soft" : b.paused ? "text-caution" : "text-up")}>{state}</p>
        </div>
        {!b.liquidated && <Toggle checked={b.enabled} label="Encender este bot" disabled={save.isPending} onChange={(v) => (v ? setAsking("on") : save.mutate({ enabled: false }))} />}
      </div>
      <p className="mt-3 max-w-[75ch]">
        {b.liquidated
          ? "Ha perdido todo su dinero ficticio. Con dinero real no habrías recuperado nada."
          : b.enabled
            ? (b.headline ?? "Está haciendo su primera revisión. Tarda alrededor de un minuto.")
            : `Tiene sus propios ${money(b.budget)} ${b.currency} ficticios, aparte de tu cuenta de práctica. ${boosted(b) ? `Decide igual que el bot sin apalancar, pero mueve ${b.leverage} veces más dinero del que pone.` : "Mueve solo el dinero que pone."}`}
      </p>
      {b.enabled && (
        <p className="mt-1 text-sm text-faint">
          {b.minute ? "Decide cada segundo. Puede abrir y cerrar en cualquier momento." : <>Solo decide una vez al día. La siguiente es el {dateTime(b.next_check)}.</>}
        </p>
      )}
      {(save.error || restart.error) && !asking && <div className="mt-3"><Notice kind="error">{(save.error ?? restart.error)?.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Dinero del bot" value={`${money(b.equity)} ${b.currency}`} sub={`de ${money(b.budget)}, ficticios`} />
        <Stat label="Ganado o perdido" value={<span className={tone(b.pnl)}>{money(b.pnl, true)}</span>} sub={`${money(b.fees + b.funding)} se han ido en comisiones`} />
        <Stat label="Hoy" value={<span className={tone(b.day_pnl)}>{money(b.day_pnl, true)}</span>} sub={b.daily_loss_pct >= 100 ? "Sin tope de pérdida" : `Tope: ${money((-b.equity * b.daily_loss_pct) / 100)}`} />
        <Stat label="Mueve ahora" value={money(b.moved)} sub={`poniendo ${money(b.margin)}`} />
      </dl>
      {b.liquidation_drop_pct !== null && (
        <p className="mt-4 max-w-[75ch] text-sm">Si todo lo que tiene se moviera a la vez un {pct(b.liquidation_drop_pct, false, 0)} en su contra, lo perdería todo. Cada operación tiene además su límite de pérdida: si saltaran todos, perdería unos {money(Math.min(b.equity, b.open.reduce((s, p) => s + Math.max(0, p.side * ((p.value ?? 0) - p.qty * p.stop_loss)), 0)))} desde ahora.</p>
      )}
      <p className="mt-4 max-w-[75ch] text-sm text-soft">
        En cada operación arriesga alrededor de un {pct(b.risk_pct, false, 1)} de su dinero, unos {money((b.equity * b.risk_pct) / 100)} {b.currency}. Paga un {pct(b.fee_pct, false)} de comisión sobre todo lo que mueve, al abrir y al cerrar. Las operaciones al alza pagan además un {pct(b.evidence.funding_day_pct, false)} al día por mantenerlas.
      </p>
      <div className="mt-4 flex flex-wrap gap-3">
        {b.open.length > 0 && <Button small onClick={() => setAsking("sell")}>Vender todo y apagar</Button>}
        {!b.enabled && !b.open.length && b.closed.length > 0 && <Button small busy={restart.isPending} onClick={() => restart.mutate(undefined)}>Empezar de nuevo con {money(b.budget)}</Button>}
      </div>
      <Confirm open={asking === "on"} title={boosted(b) ? `Encender con apalancamiento x${b.leverage}` : "Encender el bot"} action="Encender" variant="primary" busy={save.isPending} error={save.error?.message} onConfirm={() => save.mutate({ enabled: true })} onClose={close}>
        <p>El dinero es ficticio, así que no puedes perder nada real.</p>
        {level && <p className="mt-2">Con precios de 2020 a 2025{boosted(b) && `, a x${b.leverage}`}, llegó a perder la mitad en {level.own.half_pct} de cada 100 años simulados con sus 12 criptomonedas, y en {level.new.half_pct} de cada 100 con las que nunca había usado.</p>}
      </Confirm>
      <Confirm open={asking === "sell"} title="Vender todo y apagar este bot" action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={close}>
        <p>Cierra sus {b.open.length} operaciones al precio actual y lo apaga. Los otros bots no se tocan.</p>
      </Confirm>
    </section>
  );
}

function OpenTrades({ b }: { b: DailyView }) {
  if (!b.open.length) return <Empty>Ahora no tiene ninguna operación abierta.</Empty>;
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

function ClosedTrades({ b }: { b: DailyView }) {
  if (!b.closed.length) return null;
  return (
    <Panel title="Operaciones cerradas" flush>
      <ul className="max-h-96 overflow-y-auto">
        {b.closed.map((p) => (
          <li key={p.id} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 last:border-b-0 lg:px-5">
            <span className="min-w-0">
              <span className="flex items-center gap-2"><AssetName symbol={p.symbol} short /><Side side={p.side} /></span>
              <span className="mt-1 block text-xs text-faint">{p.leverage > 1 && `x${p.leverage}. `}{p.exit_label}. {p.closed_at && shortDateTime(p.closed_at)}</span>
            </span>
            <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Levels({ b }: { b: DailyView }) {
  const save = useSave(b);
  const all = tested(b);
  const [picked, setPicked] = useState(b.leverage);
  const group = (label: string, key: "own" | "new") => (
    <tbody>
      <tr><th colSpan={all.length + 1} className="whitespace-normal! pt-4! text-left font-medium text-ink!">{label}</th></tr>
      {([
        [`Los ${num(b.evidence.budget, 0)} habrían acabado en`, (v) => num(v.final, 0)],
        ["Peor bajada desde su máximo", (v) => `${v.drawdown_pct} %`],
        ["Peor día", (v) => `${v.worst_day_pct} %`.replace("-", "−")],
        ["Años en que perdió la mitad o más", (v) => `${v.half_pct} de 100`],
        ["Solo el último año", (v) => num(v.last_year, 0)],
      ] as [string, (v: Level) => string][]).map(([name, value]) => (
        <tr key={name}>
          <td className="whitespace-normal! text-soft">{name}</td>
          {all.map((l) => <td key={l.leverage} className={cx("num", l.leverage === picked && "bg-raised/60 font-semibold")}>{value(l[key])}</td>)}
        </tr>
      ))}
    </tbody>
  );
  return (
    <Panel title={boosted(b) ? "Cuánto apalancamiento" : "Qué habría hecho en el pasado"} flush>
      {boosted(b) && <div className="p-4 lg:px-5">
        <div role="group" aria-label="Apalancamiento" className="flex gap-2">
          {b.levels.map((l) => (
            <button key={l} type="button" aria-pressed={l === picked} onClick={() => setPicked(l)} className={cx("h-11 flex-1 rounded-sm border text-base font-semibold", l === picked ? "border-brand bg-raised text-brand" : "border-line text-soft hover:bg-raised")}>x{l}</button>
          ))}
        </div>
        <p className="mt-3 text-sm text-soft">Con x{picked}, una operación en la que pone 50 mueve {num(50 * picked, 0)}. Si el precio va un 10 % a su favor gana {num(5 * picked, 0)}, y si va un 10 % en su contra pierde {num(5 * picked, 0)}.</p>
        {picked !== b.leverage && <Button className="mt-3" busy={save.isPending} onClick={() => save.mutate({ leverage: picked })}>Usar x{picked}</Button>}
        {save.error && <div className="mt-3"><Notice kind="error">{save.error.message}</Notice></div>}
      </div>}
      <div className="overflow-x-auto border-t border-line first:border-t-0">
        <table className="grid-table table-fixed">
          <thead><tr><th className="w-2/5 whitespace-normal!">Con precios reales de 2020 a 2025, {b.both ? "al alza y a la baja" : "solo al alza"}</th>{all.map((l) => <th key={l.leverage} className="num">{boosted(b) ? `x${l.leverage}` : "Resultado"}</th>)}</tr></thead>
          {group("Con sus 12 criptomonedas", "own")}
          {group("Con criptomonedas que nunca había usado", "new")}
        </table>
      </div>
      <div className="max-w-[80ch] space-y-2 border-t border-line p-4 text-sm text-soft lg:px-5">
        <p>Fíate más de la segunda parte. Las 12 criptomonedas son grandes hoy porque subieron mucho, sobre todo en 2021, y eso hincha sus cifras. No es lo que puedes esperar.</p>
        <p>Estas pruebas se hicieron decidiendo una vez al día. Ahora decide cada segundo, así que opera más y paga más comisiones.</p>
        <p>No está demostrado que gane. Falla más veces de las que acierta y depende de unos pocos movimientos grandes.</p>
        {boosted(b) && <p>Ningún nivel pasó la prueba de prudencia: que la probabilidad de perder la mitad en un año no superase el 5 % en los dos grupos. El apalancamiento no hace que acierte más: multiplica lo que gana y también lo que pierde.</p>}
      </div>
    </Panel>
  );
}

function Settings({ b }: { b: DailyView }) {
  const [budget, setBudget] = useState(editable(b.budget));
  const [loss, setLoss] = useState(editable(b.daily_loss_pct));
  const m = parseDecimal(budget), l = parseDecimal(loss);
  const wrong = { m: m === null || m < 50 ? "Desde 50" : null, l: l === null || l < 0.5 || l > 100 ? "Entre 0,5 y 100" : null };
  const save = useSave(b), minute = useSave(b), both = useSave(b);
  const [twoWay, upOnly] = [true, false].map((v) => tested(b, v).find((l) => l.leverage === b.leverage)?.own);
  return (
    <Panel title="Ajustes">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (m !== null && l !== null && !wrong.m && !wrong.l) save.mutate({ budget: m, daily_loss_pct: l }); }}>
        <Field label={`Dinero para el bot (${b.currency} ficticios)`} error={wrong.m} hint="No sale de tu cuenta de práctica.">
          {(id) => <input id={id} className="field" inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />}
        </Field>
        <Field label="Tope de pérdida diaria (%)" error={wrong.l} hint="100 es sin tope. Al llegar a él no abre más hasta el día siguiente. No cierra lo que ya tiene, así que ese día puede perder más.">
          {(id) => <input id={id} className="field" inputMode="decimal" value={loss} onChange={(e) => setLoss(e.target.value)} />}
        </Field>
        {save.error && <Notice kind="error">{save.error.message}</Notice>}
        <Button type="submit" busy={save.isPending} disabled={!!wrong.m || !!wrong.l || (m === b.budget && l === b.daily_loss_pct)}>Guardar</Button>
      </form>
      <Option label="Apostar también a la baja" checked={b.both} busy={both.isPending} error={both.error?.message} onChange={(v) => both.mutate({ both: v })}>
        Encendido, también abre operaciones que ganan si el precio cae. {twoWay && upOnly && <>Con sus 12 criptomonedas, el último año habría acabado con {num(twoWay.last_year, 0)} en los dos sentidos y con {num(upOnly.last_year, 0)} solo al alza. De 2020 a 2025, con {num(twoWay.final, 0)} y {num(upOnly.final, 0)}.</>}
      </Option>
      <Option label="Operar en cualquier segundo" checked={b.minute} busy={minute.isPending} error={minute.error?.message} onChange={(v) => minute.mutate({ minute: v })}>
        Encendido, abre y cierra en el momento en que cambian las condiciones. Apagado, solo decide al cierre del día. Los límites de pérdida se vigilan siempre.
      </Option>
    </Panel>
  );
}

export function Daily({ b }: { b: DailyView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Panel title="Lo que tiene abierto" flush><OpenTrades b={b} /></Panel>
        <Levels key={b.leverage} b={b} />
      </div>
      <div className="min-w-0 space-y-5">
        <Watching b={b} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <ClosedTrades b={b} />
        <Settings b={b} />
        <p className="text-xs text-faint">Todo es una simulación: no hay ningún exchange conectado. El límite de pérdida y la liquidación se vigilan cada segundo, solo mientras el PC está encendido con la aplicación en marcha.</p>
      </div>
    </div>
  );
}
