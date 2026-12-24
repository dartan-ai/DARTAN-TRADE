"use client";

import { useState } from "react";
import { Daily } from "@/components/bot/daily";
import { Practice } from "@/components/bot/practice";
import { cx, Page, Result } from "@/components/ui";
import { useBot, useLeverage, usePractice } from "@/lib/api";
import { money, pct, tone } from "@/lib/format";
import type { DailyView, PracticeView } from "@/lib/types";

type Which = "plain" | "leveraged" | "practice";

const sides = (b: DailyView) => (b.both ? ", al alza y a la baja" : ", solo al alza");

function Compare({ plain, lev, practice, which, onChange }: { plain: DailyView; lev: DailyView; practice: PracticeView; which: Which; onChange: (w: Which) => void }) {
  const cards = [
    { id: "plain" as const, name: "Sin apalancar", b: plain, text: `Mueve solo lo que pone${sides(plain)}.` },
    { id: "leveraged" as const, name: `Apalancado x${lev.leverage}`, b: lev, text: `Mueve ${lev.leverage} veces lo que pone${sides(lev)}.` },
    { id: "practice" as const, name: "De prácticas", b: practice, text: "Opera cada hora, al alza y a la baja." },
  ];
  return (
    <div role="group" aria-label="Elige qué bot quieres ver" className="mb-5 grid gap-3 sm:grid-cols-3 lg:gap-5">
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
            {which === "practice" ? <Practice b={p} /> : <Daily key={which} b={which === "plain" ? b : l} />}
          </>
        )}
      </Result>
    </Page>
  );
}
