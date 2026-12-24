"use client";

import { useState } from "react";
import { Daily } from "@/components/bot/daily";
import { Fast } from "@/components/bot/fast";
import { ForecastTest } from "@/components/bot/forecast";
import { Goal } from "@/components/bot/goal";
import { InUse } from "@/components/bot/shared";
import { Practice } from "@/components/bot/practice";
import { cx, Notice, Page, Result } from "@/components/ui";
import { useBot, useFast, useGoal, useLeverage, usePractice } from "@/lib/api";
import { money, num, pct, shortDateTime, tone } from "@/lib/format";
import type { DailyView, FastView, GoalView, PracticeView } from "@/lib/types";

type Which = "fast" | "goal" | "plain" | "leveraged" | "practice";

const sides = (b: DailyView) => (b.both ? ", al alza y a la baja" : ", solo al alza");

function Compare({ fast, goal, plain, lev, practice, which, onChange }: { fast: FastView; goal: GoalView; plain: DailyView; lev: DailyView; practice: PracticeView; which: Which; onChange: (w: Which) => void }) {
  const cards = [
    { id: "fast" as const, name: `Rápido x${fast.leverage}`, b: fast, text: `Divisas y oro, en operaciones de minutos. Va por el intento ${fast.attempt}. No aprende todavía.` },
    { id: "goal" as const, name: "Objetivo grande", b: goal, text: `Quiere llegar a ${num(goal.goal, 0)}. Va por el intento ${goal.attempt}. Aprende cómo entrar.` },
    { id: "plain" as const, name: "Sin apalancar", b: plain, text: `Mueve solo lo que pone${sides(plain)}. No aprende.` },
    { id: "leveraged" as const, name: `Apalancado x${lev.leverage}`, b: lev, text: `Mueve ${lev.leverage} veces lo que pone${sides(lev)}. No aprende.` },
    { id: "practice" as const, name: "De prácticas", b: practice, text: "Hace apuestas pequeñas, al alza y a la baja. Aprende cuánto apostar." },
  ];
  return (
    <div role="group" aria-label="Elige qué bot quieres ver" className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
      {cards.map(({ id, name, b, text }) => (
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
          <span className="mt-2 block text-sm text-faint">{text}{b.open.length > 0 && ` Ahora: ${b.open.length} ${b.open.length === 1 ? "abierta" : "abiertas"}.`}</span>
          <InUse b={b} />
          <span className="mt-1 flex justify-between gap-2 text-sm"><span className="text-soft">Comisiones</span><span className="font-medium">{money(b.fees + b.funding)}</span></span>
        </button>
      ))}
    </div>
  );
}

function Late({ bots }: { bots: [string, { late_since: number | null }][] }) {
  const late = bots.filter(([, b]) => b.late_since !== null);
  if (!late.length) return null;
  const since = Math.min(...late.map(([, b]) => b.late_since!));
  return (
    <div className="mb-5">
      <Notice kind="warning">
        {late.length === 1 ? `El bot «${late[0]![0]}» lleva sin mirar el mercado` : "Hay bots que llevan sin mirar el mercado"} desde {shortDateTime(new Date(since * 1000).toISOString())}
        {late.length > 1 && `: ${late.map(([n]) => n).join(", ")}`}. Suele ser un corte de Internet o de Kraken, y vuelve solo cuando se arregla. Si dura más de una hora, reinicia la aplicación en el PC.
      </Notice>
    </div>
  );
}

export default function BotPage() {
  const fast = useFast(), goal = useGoal(), plain = useBot(), leverage = useLeverage(), practice = usePractice();
  const [which, setWhich] = useState<Which>("fast");
  const all = [fast, goal, plain, leverage, practice];
  const data = fast.data && goal.data && plain.data && leverage.data && practice.data ? { f: fast.data, g: goal.data, b: plain.data, l: leverage.data, p: practice.data } : undefined;
  const query = { data, error: all.find((q) => q.error)?.error ?? null, isPending: !data, refetch: () => all.forEach((q) => void q.refetch()) };
  return (
    <Page title="Bot automático" intro="Cinco bots que operan solos, con dinero ficticio y precios reales. Pueden abrir y cerrar en cualquier segundo. Cada uno tiene su propio dinero y te cuenta por qué hace cada cosa.">
      <Result of={query}>
        {({ f, g, b, l, p }) => (
          <>
            <Late bots={[["Rápido", f], ["Objetivo grande", g], ["Sin apalancar", b], ["Apalancado", l], ["De prácticas", p]]} />
            <Compare fast={f} goal={g} plain={b} lev={l} practice={p} which={which} onChange={setWhich} />
            <ForecastTest />
            {which === "fast" ? <Fast b={f} /> : which === "goal" ? <Goal b={g} /> : which === "practice" ? <Practice b={p} /> : <Daily key={which} b={which === "plain" ? b : l} />}
          </>
        )}
      </Result>
    </Page>
  );
}
