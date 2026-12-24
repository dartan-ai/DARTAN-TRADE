"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Diary, MinuteSwitch, Watching } from "@/components/bot/shared";
import { Leveraged } from "@/components/bot/leveraged";
import { Practice } from "@/components/bot/practice";
import { LivePrice } from "@/components/market";
import { Button, Confirm, cx, Empty, Field, Notice, Page, Panel, Result, Stat, Toggle } from "@/components/ui";
import { api, useAction, useBot, useLeverage, usePractice } from "@/lib/api";
import { ago, dateTime, day, editable, money, num, parseDecimal, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BotPeriod, BotView, LeverageView, PracticeView } from "@/lib/types";

const REFRESH = ["bot", "leverage", "account", "trades", "equity", "kinds", "rules"];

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
          {b.checked_at && <>Última decisión diaria {ago(b.checked_at)}. </>}La siguiente es el {dateTime(b.next_check)}, o cuando enciendas el PC.{b.minute && " Entre medias puede comprar en cualquier minuto."}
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
          <p className="figures mt-1 text-xs text-faint">Comprada {ago(p.opened_at)} a {price(p.entry_price)}. Ahora está a <LivePrice symbol={p.symbol} fallback={p.mark} /> y vende si baja a {price(p.stop_loss)}.</p>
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
        <p>No apuesta a que los precios bajen; eso lo hace el bot de prácticas. En este se probó de 2020 a 2025 y habría acabado con menos dinero, porque las caídas tienen rebotes bruscos.</p>
        <p>Opera poco a propósito. Las reglas que compran y venden varias veces al día perdieron dinero en todas las pruebas, porque cada compra y su venta cuestan alrededor de un {pct(2 * b.evidence.fee_pct, false, 1)} en comisiones.</p>
      </div>
    </Panel>
  );
}

function Settings({ b, tested }: { b: BotView; tested: LeverageView["evidence"]["minute"]["plain"] }) {
  const { own, new: fresh, new_drawdown: fall } = tested;
  const minute = useAction((v: boolean) => api("/bot", { method: "PUT", body: { enabled: b.enabled, budget: b.budget, daily_loss_pct: b.daily_loss_pct, minute: v } }), REFRESH);
  const [budget, setBudget] = useState(editable(b.budget));
  const [loss, setLoss] = useState(editable(b.daily_loss_pct));
  const m = parseDecimal(budget), l = parseDecimal(loss);
  const wrong = { m: m === null || m < 50 ? "Desde 50" : null, l: l === null || l < 0.5 || l > 20 ? "Entre 0,5 y 20" : null };
  const save = useAction(() => api("/bot", { method: "PUT", body: { enabled: b.enabled, budget: m, daily_loss_pct: l } }), REFRESH);
  return (
    <Panel title="Ajustes">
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
      <MinuteSwitch checked={b.minute} busy={minute.isPending} error={minute.error?.message} onChange={(v) => minute.mutate(v)}>
        En la prueba de 2020 a 2025 dio casi igual: {num(own[1], 0)} en vez de {num(own[0], 0)} con sus 12 criptomonedas. Con las que nunca había usado acabó con {num(fresh[1], 0)} en vez de {num(fresh[0], 0)}, pero su peor bajada fue mayor: {fall[1]} % en vez de {fall[0]} %. Por eso empieza apagado.
      </MinuteSwitch>
    </Panel>
  );
}

type Which = "plain" | "leveraged" | "practice";

function Compare({ plain, lev, practice, which, onChange }: { plain: BotView; lev: LeverageView; practice: PracticeView; which: Which; onChange: (w: Which) => void }) {
  const cards = [
    { id: "plain" as const, name: "Sin apalancar", b: plain, moves: plain.invested, text: "Mueve solo lo que pone." },
    { id: "leveraged" as const, name: `Apalancado x${lev.leverage}`, b: lev, moves: lev.moved, text: `Mueve ${lev.leverage} veces lo que pone.` },
    { id: "practice" as const, name: "De prácticas", b: practice, moves: practice.moved, text: "Opera cada hora, al alza y a la baja." },
  ];
  return (
    <div role="group" aria-label="Elige qué bot quieres ver" className="mb-5 grid gap-3 sm:grid-cols-3 lg:gap-5">
      {cards.map(({ id, name, b, moves, text }) => (
        <button
          key={id} type="button" aria-pressed={which === id} onClick={() => onChange(id)}
          className={cx("figures min-w-0 rounded-2xl border p-4 text-left transition-colors lg:p-5", which === id ? "border-brand bg-panel" : "border-line bg-panel/50 hover:bg-panel")}
        >
          <span className="flex flex-wrap items-center justify-between gap-x-3">
            <span className="font-semibold">{name}</span>
            <span className={cx("text-sm", b.enabled ? "text-up" : "text-faint")}>{b.enabled ? "Encendido" : "Apagado"}</span>
          </span>
          <span className="mt-3 block text-2xl font-semibold">{money(b.equity)}</span>
          <span className={cx("block text-sm font-medium", tone(b.pnl) || "text-soft")}>{money(b.pnl, true)} ({pct((b.pnl / b.budget) * 100, true, 1)})</span>
          <span className="mt-2 block text-sm text-faint">{text}{b.open.length > 0 && ` Ahora: ${money(moves)}.`}</span>
        </button>
      ))}
    </div>
  );
}

export default function BotPage() {
  const plain = useBot(), leverage = useLeverage(), practice = usePractice();
  const [which, setWhich] = useState<Which>("practice");
  const all = [plain, leverage, practice];
  const data = plain.data && leverage.data && practice.data ? { b: plain.data, l: leverage.data, p: practice.data } : undefined;
  const query = { data, error: all.find((q) => q.error)?.error ?? null, isPending: !data, refetch: () => all.forEach((q) => void q.refetch()) };
  return (
    <Page title="Bot automático" intro="Tres bots que operan solos, con dinero ficticio y precios reales. Cada uno tiene su propio dinero y te cuenta por qué hace cada cosa.">
      <Result of={query}>
        {({ b, l, p }) => (
          <>
            <Compare plain={b} lev={l} practice={p} which={which} onChange={setWhich} />
            {which === "leveraged" ? <Leveraged b={l} /> : which === "practice" ? <Practice b={p} /> : (
              <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
                <div className="min-w-0 space-y-5">
                  <Hero b={b} />
                  <Panel title="Lo que tiene comprado" flush><OpenTrades b={b} /></Panel>
                  <Past b={b} />
                </div>
                <div className="min-w-0 space-y-5">
                  <Watching b={b} />
                  <Panel title="Diario" flush><Diary b={b} /></Panel>
                  <Settings b={b} tested={l.evidence.minute.plain} />
                  <p className="text-xs text-faint">El límite de pérdida de cada operación se vigila cada 2 segundos, solo mientras el PC está encendido con la aplicación en marcha.</p>
                </div>
              </div>
            )}
          </>
        )}
      </Result>
    </Page>
  );
}
