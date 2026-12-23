"use client";

import { Check, X } from "lucide-react";
import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Button, Confirm, cx, Empty, Field, Notice, Page, Panel, Result, Stat, Toggle } from "@/components/ui";
import { api, useAction, useBot } from "@/lib/api";
import { ago, dateTime, day, editable, money, num, parseDecimal, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BotPeriod, BotReading, BotView } from "@/lib/types";

const REFRESH = ["bot", "account", "trades", "equity", "kinds", "rules"];

function Hero({ b }: { b: BotView }) {
  const [selling, setSelling] = useState(false);
  const save = useAction((enabled: boolean) => api("/bot", { method: "PUT", body: { enabled, budget: b.budget, daily_loss_pct: b.daily_loss_pct } }), REFRESH);
  const stop = useAction(() => api("/bot/stop", { method: "POST" }), REFRESH, () => setSelling(false));
  const state = !b.enabled ? "Apagado" : b.paused ? "Encendido, sin comprar hasta mañana" : "Encendido";
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm text-soft">Estado</h2>
          <p className={cx("mt-0.5 text-xl font-semibold", !b.enabled ? "text-soft" : b.paused ? "text-caution" : "text-up")}>{state}</p>
        </div>
        <Toggle checked={b.enabled} label="Encender el bot" disabled={save.isPending} onChange={(v) => save.mutate(v)} />
      </div>
      <p className="mt-3 max-w-[75ch]">
        {b.enabled
          ? (b.headline ?? "Está haciendo su primera revisión. Tarda alrededor de un minuto.")
          : `Al encenderlo opera solo con ${money(b.budget)} ${b.currency} ficticios de tu cuenta de práctica.`}
      </p>
      {b.enabled && (
        <p className="mt-1 text-sm text-faint">
          {b.checked_at && <>Última revisión {ago(b.checked_at)}. </>}La siguiente es el {dateTime(b.next_check)}, o cuando enciendas el PC.
        </p>
      )}
      {save.error && <div className="mt-3"><Notice kind="error">{save.error.message}</Notice></div>}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <Stat label="Dinero del bot" value={`${money(b.equity)} ${b.currency}`} sub={`de ${money(b.budget)}, ficticios`} />
        <Stat label="Ganado o perdido" value={<span className={tone(b.pnl)}>{money(b.pnl, true)}</span>} sub="Con comisiones" />
        <Stat label="Hoy" value={<span className={tone(b.day_pnl)}>{money(b.day_pnl, true)}</span>} sub={`Tope: ${money((-b.equity * b.daily_loss_pct) / 100)}`} />
        <Stat label="Invertido ahora" value={money(b.invested)} sub={`${b.open.length} de ${b.limits.max_positions} operaciones`} />
      </dl>
      <p className="mt-4 max-w-[75ch] text-sm text-soft">
        En cada compra arriesga como mucho un {pct(b.risk_pct, false, 1)} de su dinero, unos {money((b.equity * b.risk_pct) / 100)} {b.currency}. Vuelve a invertir lo que gana y, cuanto más gana, más baja ese porcentaje, hasta el 1 % cuando dobla lo que le diste. Si pierde, no arriesga más para recuperarse.
      </p>
      {b.open.length > 0 && <Button small className="mt-4" onClick={() => setSelling(true)}>Vender todo y apagar</Button>}
      <Confirm open={selling} title="Vender todo y apagar el bot" action="Vender y apagar" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Vende las {b.open.length} operaciones del bot al precio actual y lo apaga. Lo que hayas comprado tú no se toca.</p>
      </Confirm>
    </section>
  );
}

function OpenTrades({ b }: { b: BotView }) {
  if (!b.open.length) return <Empty>No tiene nada comprado.</Empty>;
  return (
    <ul>
      {b.open.map((p) => (
        <li key={p.id} className="border-b border-line/60 p-4 last:border-b-0 lg:px-5">
          <div className="flex items-baseline justify-between gap-3">
            <AssetName symbol={p.symbol} short />
            <span className={cx("figures font-semibold", tone(p.pnl))}>{money(p.pnl, true)} ({pct(p.pnl_pct, true)})</span>
          </div>
          {p.why && <p className="mt-2 max-w-[75ch] text-sm text-soft">{p.why}</p>}
          <p className="figures mt-1 text-xs text-faint">Comprada {ago(p.opened_at)} a {price(p.entry_price)}. Ahora está a {price(p.mark)} y vende si baja a {price(p.stop_loss)}.</p>
        </li>
      ))}
    </ul>
  );
}

const ACTION: Record<BotReading["action"], { text: string; cls: string }> = {
  buy: { text: "Compra", cls: "text-up" }, hold: { text: "Mantiene", cls: "text-up" }, sell: { text: "Vende", cls: "text-down" },
  wait: { text: "Espera", cls: "text-soft" }, none: { text: "Sin datos", cls: "text-faint" },
};

function Watching({ b }: { b: BotView }) {
  if (!b.readings.length) return <Empty>{b.enabled ? "La primera revisión está en marcha." : "Enciende el bot para ver qué opina de cada criptomoneda."}</Empty>;
  return (
    <ul>
      {[...b.readings].sort((x, y) => (y.score ?? -1) - (x.score ?? -1)).map((r) => (
        <li key={r.symbol} className="border-b border-line/60 last:border-b-0">
          <details>
            <summary className="flex min-h-12 list-none items-center gap-3 px-4 py-2 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
              <span className="w-28 shrink-0"><AssetName symbol={r.symbol} short /></span>
              {r.score !== null && (
                <span className="flex shrink-0 gap-1" role="img" aria-label={`Cumple ${r.score} de ${r.checks.length} condiciones`}>
                  {r.checks.map((c) => <span key={c.key} className={cx("h-2 w-4 rounded-full", c.ok ? "bg-up" : "bg-raised")} />)}
                </span>
              )}
              <span className={cx("ml-auto text-sm font-medium", ACTION[r.action].cls)}>{ACTION[r.action].text}</span>
            </summary>
            <div className="space-y-2 px-4 pb-4 text-sm lg:px-5">
              <p>{r.text}</p>
              <ul className="space-y-1 text-soft">
                {r.checks.map((c) => (
                  <li key={c.key} className="flex items-start gap-2">
                    {c.ok ? <Check className="mt-0.5 size-4 shrink-0 text-up" aria-label="Se cumple" /> : <X className="mt-0.5 size-4 shrink-0 text-faint" aria-label="No se cumple" />}
                    {c.text}
                  </li>
                ))}
              </ul>
              {r.move_pct !== null && <p className="text-soft">La IA calcula que en una semana puede moverse un {pct(r.move_pct, false, 1)}. No sabe hacia dónde.</p>}
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}

function Diary({ b }: { b: BotView }) {
  if (!b.diary.length) return <Empty>Aquí contará cada cosa que haga y por qué.</Empty>;
  return (
    <ul className="max-h-96 overflow-y-auto">
      {b.diary.map((d, i) => (
        <li key={`${d.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
          <p className={d.kind === "wait" ? "text-soft" : undefined}>{d.text}</p>
          <p className="mt-0.5 text-xs text-faint">{shortDateTime(d.at)}</p>
        </li>
      ))}
    </ul>
  );
}

function Past({ b }: { b: BotView }) {
  const rows: [string, (p: BotPeriod) => string, ((p: BotPeriod) => string)?][] = [
    [`Con ${money(b.evidence.periods[0]?.budget)} habría acabado con`, (p) => money(p.final)],
    ["Resultado", (p) => pct(p.return_pct, true, 1), (p) => tone(p.return_pct)],
    ["Media por día", (p) => money(p.per_day, true), (p) => tone(p.per_day)],
    ["Peor bajada desde su máximo", (p) => pct(-p.drawdown_pct, false, 1)],
    ["Peor día", (p) => pct(p.worst_day_pct, false, 1)],
    ["Operaciones al mes", (p) => num(p.trades_month, 1)],
    ["Operaciones con ganancia", (p) => pct(p.win_rate, false, 0)],
    ["Comprar las 12 y no tocarlas", (p) => pct(p.coins_pct, true, 0)],
  ];
  return (
    <Panel title="Qué habría hecho con precios reales del pasado" flush>
      <div>
        <table className="grid-table table-fixed">
          <thead><tr><th className="w-2/5" />{b.evidence.periods.map((p) => <th key={p.name} className="num whitespace-normal! align-top">{p.name}<span className="block font-normal text-faint">{day(p.from)} a {day(p.to)}</span></th>)}</tr></thead>
          <tbody>{rows.map(([label, value, cls]) => <tr key={label}><td className="whitespace-normal! text-soft">{label}</td>{b.evidence.periods.map((p) => <td key={p.name} className={cx("num font-medium", cls?.(p))}>{value(p)}</td>)}</tr>)}</tbody>
        </table>
      </div>
      <div className="max-w-[80ch] space-y-2 border-t border-line p-4 text-sm text-soft lg:px-5">
        <p>Su punto fuerte ha sido perder poco cuando todo cae. No está demostrado que gane: son pocas operaciones y el resultado puede deberse a la suerte. Pierde más veces de las que gana y depende de unas pocas subidas grandes.</p>
        <p>También se probó con criptomonedas que nunca había usado, de 2020 a 2025: ganó en 53 de cada 100 periodos de un año, casi como lanzar una moneda.</p>
        <p>Un mal día puede doler: en esa prueba llegó a perder un 22 % en 24 horas. Para no depender de una sola, si una criptomoneda pasa del 35 % de su dinero, vende lo que sobra.</p>
        <p>No apuesta a que los precios bajen. Se probó de 2020 a 2025 y habría acabado con menos dinero, porque las caídas tienen rebotes bruscos.</p>
        <p>Opera poco a propósito. Las reglas que compran y venden varias veces al día perdieron dinero en todas las pruebas, porque cada compra y su venta cuestan alrededor de un {pct(2 * b.evidence.fee_pct, false, 1)} en comisiones.</p>
      </div>
    </Panel>
  );
}

function Settings({ b }: { b: BotView }) {
  const [budget, setBudget] = useState(editable(b.budget));
  const [loss, setLoss] = useState(editable(b.daily_loss_pct));
  const m = parseDecimal(budget), l = parseDecimal(loss);
  const wrong = { m: m === null || m < 50 ? "Desde 50" : null, l: l === null || l < 0.5 || l > 20 ? "Entre 0,5 y 20" : null };
  const save = useAction(() => api("/bot", { method: "PUT", body: { enabled: b.enabled, budget: m, daily_loss_pct: l } }), REFRESH);
  return (
    <Panel title="Tus dos ajustes">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!wrong.m && !wrong.l) save.mutate(undefined); }}>
        <Field label={`Dinero para el bot (${b.currency} ficticios)`} error={wrong.m} hint="Sale de tu cuenta de práctica.">
          {(id) => <input id={id} className="field" inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />}
        </Field>
        <Field
          label="Tope de pérdida diaria (%)" error={wrong.l}
          hint={m && l ? `Si en un día pierde ${money((m * l) / 100)}, no compra más hasta el día siguiente. No vende lo que ya tiene, así que ese día puede perder algo más.` : undefined}
        >
          {(id) => <input id={id} className="field" inputMode="decimal" value={loss} onChange={(e) => setLoss(e.target.value)} />}
        </Field>
        {save.error && <Notice kind="error">{save.error.message}</Notice>}
        <Button type="submit" busy={save.isPending} disabled={!!wrong.m || !!wrong.l || (m === b.budget && l === b.daily_loss_pct)}>Guardar</Button>
      </form>
    </Panel>
  );
}

export default function BotPage() {
  const bot = useBot();
  return (
    <Page title="Bot automático" intro="Compra y vende solo, con dinero ficticio y precios reales. Revisa 12 criptomonedas una vez al día y te cuenta por qué hace cada cosa.">
      <Result of={bot}>
        {(b) => (
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-5">
              <Hero b={b} />
              <Panel title="Lo que tiene comprado" flush><OpenTrades b={b} /></Panel>
              <Past b={b} />
            </div>
            <div className="min-w-0 space-y-5">
              <Panel title="Qué está mirando" aside={`Compra con ${b.needed} de 4 condiciones`} flush><Watching b={b} /></Panel>
              <Panel title="Diario" flush><Diary b={b} /></Panel>
              <Settings b={b} />
              <p className="text-xs text-faint">El límite de pérdida de cada operación se vigila cada 2 segundos, solo mientras el PC está encendido con la aplicación en marcha.</p>
            </div>
          </div>
        )}
      </Result>
    </Page>
  );
}
