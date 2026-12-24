"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Diary, Side } from "@/components/bot/shared";
import { LivePrice } from "@/components/market";
import { Button, Confirm, cx, Empty, Field, Notice, Panel, Stat, Toggle } from "@/components/ui";
import { api, useAction } from "@/lib/api";
import { ago, dateTime, editable, money, num, parseDecimal, pct, price, shortDateTime, tone } from "@/lib/format";
import type { LessonGroup, LessonGroups, PracticeView } from "@/lib/types";

const REFRESH = ["practice"];
const ENOUGH = 100; // con menos operaciones no se enseñan conclusiones

function Hero({ b }: { b: PracticeView }) {
  const [selling, setSelling] = useState(false);
  const save = useAction((enabled: boolean) => api("/bot/practice", { method: "PUT", body: { enabled, budget: b.budget, daily_loss_pct: b.daily_loss_pct } }), REFRESH);
  const stop = useAction(() => api("/bot/practice/stop", { method: "POST" }), REFRESH, () => setSelling(false));
  const restart = useAction(() => api("/bot/practice/restart", { method: "POST" }), REFRESH);
  const past = b.evidence.last;
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">Bot de prácticas</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", !b.enabled ? "text-soft" : b.paused ? "text-caution" : "text-up")}>
            {!b.enabled ? "Apagado" : b.paused ? "Encendido, sin abrir más hasta mañana" : "Encendido"}
          </p>
        </div>
        {!b.liquidated && <Toggle checked={b.enabled} label="Encender el bot de prácticas" disabled={save.isPending} onChange={(v) => save.mutate(v)} />}
      </div>
      <p className="mt-3 max-w-[75ch]">
        {b.enabled ? (b.headline ?? "Está haciendo su primera revisión. Tarda alrededor de un minuto.") : "Opera cada hora, tanto si los precios suben como si bajan, y apunta cómo le sale. Todo con dinero ficticio."}
      </p>
      {b.enabled && <p className="mt-1 text-sm text-faint">{b.checked_at && <>Última revisión {ago(b.checked_at)}. </>}La siguiente es el {dateTime(b.next_check)}.</p>}
      {(save.error ?? restart.error) && <div className="mt-3"><Notice kind="error">{(save.error ?? restart.error)?.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Dinero del bot" value={`${money(b.equity)} ${b.currency}`} sub={`de ${money(b.budget)}, ficticios`} />
        <Stat label="Ganado o perdido" value={<span className={tone(b.pnl)}>{money(b.pnl, true)}</span>} sub="Con comisiones" />
        <Stat label="Se ha ido en comisiones" value={money(b.fees + b.funding)} sub="y mantener operaciones" />
        <Stat label="Operaciones" value={`${b.open.length} abiertas`} sub={`${b.lessons.total.trades} cerradas`} />
      </dl>
      <div className="mt-4">
        <Notice kind="warning">
          Su fin es practicar, no ganar. Con precios reales del último año, estas mismas reglas habrían dejado {num(b.evidence.budget, 0)} en {num(past.final, 0)}. Haría unas {num(past.trades_day, 1)} operaciones al día y acertaría en {past.win_pct} de cada 100.
        </Notice>
      </div>
      <div className="mt-4 flex flex-wrap gap-3">
        {b.open.length > 0 && <Button small onClick={() => setSelling(true)}>Vender todo y apagar</Button>}
        {!b.enabled && !b.open.length && b.closed.length > 0 && <Button small busy={restart.isPending} onClick={() => restart.mutate(undefined)}>Empezar de nuevo con {money(b.budget)}</Button>}
      </div>
      <Confirm open={selling} title="Vender todo y apagar el bot de prácticas" action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Cierra sus {b.open.length} operaciones al precio actual y lo apaga. Su cuaderno no se borra.</p>
      </Confirm>
    </section>
  );
}

export function OpenTrades({ b }: { b: Pick<PracticeView, "open"> }) {
  if (!b.open.length) return <Empty>Ahora no tiene ninguna operación abierta.</Empty>;
  return (
    <ul>
      {b.open.map((p) => (
        <li key={p.id} className="border-b border-line/60 p-4 last:border-b-0 lg:px-5">
          <div className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2"><AssetName symbol={p.symbol} short /><Side side={p.side} /></span>
            <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)}</span>
          </div>
          <p className="mt-2 max-w-[75ch] text-sm text-soft">{p.why}</p>
          <p className="figures mt-1 text-xs text-faint">Abierta {ago(p.opened_at)} a {price(p.entry_price)}. Ahora está a <LivePrice symbol={p.symbol} fallback={p.mark} />.</p>
        </li>
      ))}
    </ul>
  );
}

export function Notebook({ groups }: { groups: LessonGroups }) {
  const { total, kind, side, clear, coin } = groups;
  const rows = (title: string, groups: LessonGroup[]) => (
    <tbody>
      <tr><th colSpan={4} className="pt-4! text-left font-medium text-ink!">{title}</th></tr>
      {groups.map((g) => (
        <tr key={g.name}>
          <td className="whitespace-normal! text-soft">{g.name.split("/")[0]}</td>
          <td className="num">{g.trades}</td>
          <td className="num">{pct((g.wins / g.trades) * 100, false, 0)}</td>
          <td className={cx("num font-medium", tone(g.pnl))}>{money(g.pnl, true)}</td>
        </tr>
      ))}
    </tbody>
  );
  return (
    <Panel title="Su cuaderno: cómo le va saliendo" flush>
      {!total.trades ? <Empty>Cuando cierre su primera operación, aquí verás qué le funciona y qué no.</Empty> : (
        <>
          <p className="p-4 text-sm lg:px-5">
            {total.trades < ENOUGH
              ? `Lleva ${total.trades} ${total.trades === 1 ? "operación cerrada" : "operaciones cerradas"}. Con menos de ${ENOUGH}, estas cifras pueden ser pura suerte.`
              : `Lleva ${total.trades} operaciones cerradas. Ya empiezan a decir algo, aunque no garantizan lo que pasará.`}
          </p>
          <div className="overflow-x-auto border-t border-line">
            <table className="grid-table table-fixed">
              <thead><tr><th className="w-2/5" /><th className="num">Cerradas</th><th className="num">Aciertos</th><th className="num">Resultado</th></tr></thead>
              {kind && rows("Según el tipo de apuesta", kind)}
              {rows("Según la dirección", side)}
              {rows("Según lo claro que lo veía", clear)}
              {rows("Según la criptomoneda", coin)}
            </table>
          </div>
        </>
      )}
<<<<<<< HEAD
=======
    </Panel>
  );
}

function Learned({ b }: { b: PracticeView }) {
  const { size, memory, saved, total } = b.lessons;
  return (
    <Panel title="Qué ha aprendido" flush>
      <ul className="border-b border-line">
        {size.map((s) => {
          const change = Math.round((s.size - 1) * 100);
          return (
            <li key={s.checks} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 last:border-b-0 lg:px-5">
              <span>Cuando ve {s.checks} de 4 condiciones</span>
              <span className="figures text-right font-semibold">{change === 0 ? "Apuesta lo normal" : `Apuesta un ${Math.abs(change)} % ${change > 0 ? "más" : "menos"}`}</span>
            </li>
          );
        })}
      </ul>
      <div className="space-y-2 p-4 text-sm text-soft lg:px-5">
        <p>Antes de cada operación mira cómo acabaron las últimas {memory.total} que veía igual de claras. Si perdieron, apuesta menos; si ganaron, más. Nunca baja de la mitad ni pasa de una vez y media.</p>
        <p>{memory.own === 0 ? `Ha empezado repasando ${memory.total} operaciones que habría hecho este último año. Las irá cambiando por las suyas.` : `De esas ${memory.total}, ${memory.own} ${memory.own === 1 ? "es suya" : "son suyas"}. ${memory.own < memory.total ? "Las demás las repasó con precios del último año." : ""}`}</p>
        {total.trades > 0 && <p>En sus operaciones cerradas, lo aprendido le ha {saved < 0 ? "costado" : "ahorrado o sumado"} <span className="figures font-medium text-ink">{money(Math.abs(saved))} {b.currency}</span> frente a apostar siempre lo mismo.</p>}
        <p>En las pruebas esto ayudó poco: mejoró tres de cuatro casos. Aprende cuánto apostar, no a adivinar el precio.</p>
      </div>
>>>>>>> origin/main
    </Panel>
  );
}

function Learned({ b }: { b: PracticeView }) {
  const { size, memory, saved, total } = b.lessons;
  return (
    <Panel title="Qué ha aprendido" flush>
      <ul className="border-b border-line">
        {size.map((s) => {
          const change = Math.round((s.size - 1) * 100);
          return (
            <li key={s.checks} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 last:border-b-0 lg:px-5">
              <span>Cuando ve {s.checks} de 4 condiciones</span>
              <span className="figures text-right font-semibold">{change === 0 ? "Apuesta lo normal" : `Apuesta un ${Math.abs(change)} % ${change > 0 ? "más" : "menos"}`}</span>
            </li>
          );
        })}
      </ul>
      <div className="space-y-2 p-4 text-sm text-soft lg:px-5">
        <p>Antes de cada operación mira cómo acabaron las últimas {memory.total} que veía igual de claras. Si perdieron, apuesta menos; si ganaron, más. Nunca baja de la mitad ni pasa de una vez y media.</p>
        <p>{memory.own === 0 ? `Ha empezado repasando ${memory.total} operaciones que habría hecho este último año. Las irá cambiando por las suyas.` : `De esas ${memory.total}, ${memory.own} ${memory.own === 1 ? "es suya" : "son suyas"}. ${memory.own < memory.total ? "Las demás las repasó con precios del último año." : ""}`}</p>
        {total.trades > 0 && <p>En sus operaciones cerradas, lo aprendido le ha {saved < 0 ? "costado" : "ahorrado o sumado"} <span className="figures font-medium text-ink">{money(Math.abs(saved))} {b.currency}</span> frente a apostar siempre lo mismo.</p>}
        <p>En las pruebas esto ayudó poco: mejoró tres de cuatro casos. Aprende cuánto apostar, no a adivinar el precio.</p>
      </div>
    </Panel>
  );
}

export function ClosedTrades({ b }: { b: Pick<PracticeView, "closed"> }) {
  if (!b.closed.length) return null;
  return (
    <Panel title="Últimas operaciones cerradas" flush>
      <ul className="max-h-96 overflow-y-auto">
        {b.closed.map((p) => (
          <li key={p.id} className="flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-3 last:border-b-0 lg:px-5">
            <span className="min-w-0">
              <span className="flex items-center gap-2"><AssetName symbol={p.symbol} short /><Side side={p.side} /></span>
              <span className="mt-1 block text-xs text-faint">{p.exit_label}. {p.closed_at && shortDateTime(p.closed_at)}</span>
            </span>
            <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function Watching({ b, title, needed }: { b: Pick<PracticeView, "readings" | "enabled">; title: string; needed: number }) {
  const strength = (r: PracticeView["readings"][number]) => Math.max(r.up, r.down);
  return (
    <Panel title={title} flush>
      {!b.readings.length ? <Empty>{b.enabled ? "La primera revisión está en marcha." : "Enciéndelo para ver qué opina de cada criptomoneda."}</Empty> : (
        <ul>
          {[...b.readings].sort((x, y) => strength(y) - strength(x)).map((r) => (
            <li key={r.symbol} className="border-b border-line/60 last:border-b-0">
              <details>
                <summary className="flex min-h-12 list-none items-center gap-3 px-4 py-2 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
                  <span className="w-20 shrink-0"><AssetName symbol={r.symbol} short /></span>
                  <span className={cx("ml-auto text-sm font-medium", strength(r) < needed ? "text-soft" : r.up >= r.down ? "text-up" : "text-down")}>
                    {strength(r) < needed ? "Sin dirección clara" : r.up >= r.down ? `Subiendo, ${r.up} de 4` : `Bajando, ${r.down} de 4`}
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
    </Panel>
  );
}

function Settings({ b }: { b: PracticeView }) {
  const [budget, setBudget] = useState(editable(b.budget));
  const [loss, setLoss] = useState(editable(b.daily_loss_pct));
  const m = parseDecimal(budget), l = parseDecimal(loss);
  const wrong = { m: m === null || m < 50 ? "Desde 50" : null, l: l === null || l < 0.5 || l > 20 ? "Entre 0,5 y 20" : null };
  const save = useAction(() => api("/bot/practice", { method: "PUT", body: { enabled: b.enabled, budget: m, daily_loss_pct: l } }), REFRESH);
  return (
    <Panel title="Ajustes">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!wrong.m && !wrong.l) save.mutate(undefined); }}>
        <Field label={`Dinero para el bot (${b.currency} ficticios)`} error={wrong.m} hint="No sale de tu cuenta de práctica.">
          {(id) => <input id={id} className="field" inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />}
        </Field>
        <Field label="Tope de pérdida diaria (%)" error={wrong.l} hint="Al llegar a él no abre más hasta el día siguiente.">
          {(id) => <input id={id} className="field" inputMode="decimal" value={loss} onChange={(e) => setLoss(e.target.value)} />}
        </Field>
        {save.error && <Notice kind="error">{save.error.message}</Notice>}
        <Button type="submit" busy={save.isPending} disabled={!!wrong.m || !!wrong.l || (m === b.budget && l === b.daily_loss_pct)}>Guardar</Button>
      </form>
    </Panel>
  );
}

export function Practice({ b }: { b: PracticeView }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-5">
        <Hero b={b} />
        <Panel title="Lo que tiene abierto" flush><OpenTrades b={b} /></Panel>
        <Learned b={b} />
<<<<<<< HEAD
        <Notebook groups={b.lessons} />
=======
        <Notebook b={b} />
>>>>>>> origin/main
      </div>
      <div className="min-w-0 space-y-5">
        <Watching b={b} title="Qué vio en la última hora" needed={b.needed} />
        <Panel title="Diario" flush><Diary b={b} /></Panel>
        <ClosedTrades b={b} />
        <Settings b={b} />
        <p className="text-xs text-faint">Todo es una simulación: no hay ningún exchange conectado. Paga un {pct(b.fee_pct, false)} de comisión al abrir y al cerrar. Los límites de pérdida se vigilan cada 2 segundos, solo mientras el PC está encendido con la aplicación en marcha.</p>
      </div>
    </div>
  );
}
