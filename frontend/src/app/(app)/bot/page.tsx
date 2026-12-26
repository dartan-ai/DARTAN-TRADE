"use client";

import { useState } from "react";
import { Bot } from "@/components/bot/bot";
import { ForecastTest } from "@/components/bot/forecast";
import { about, NAMES } from "@/components/bot/hero";
import { InUse } from "@/components/bot/shared";
import { Turbo } from "@/components/bot/turbo";
import { cx, Notice, Page, Result } from "@/components/ui";
import { useBots } from "@/lib/api";
import { money, pct, shortDateTime, tone } from "@/lib/format";
import type { AnyBot, BotId } from "@/lib/types";

function Compare({ bots, which, onChange }: { bots: AnyBot[]; which: BotId; onChange: (w: BotId) => void }) {
  return (
    <div role="group" aria-label="Elige qué bot quieres ver" className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      {bots.map((b) => (
        <button
          key={b.id} type="button" aria-pressed={which === b.id} onClick={() => onChange(b.id)}
          className={cx("figures flex min-w-0 flex-col items-stretch justify-start rounded-2xl border p-4 text-left transition-colors lg:p-5", which === b.id ? "border-brand bg-panel" : "border-line bg-panel/50 hover:bg-panel")}
        >
          <span className="flex flex-wrap items-center justify-between gap-x-3">
            <span className="font-semibold">{NAMES[b.id]}{b.leverage > 1 && ` x${b.leverage}`}</span>
            <span className={cx("text-sm", b.enabled ? "text-up" : "text-faint")}>{b.enabled ? "Encendido" : "Apagado"}</span>
          </span>
          <span className="mt-3 block text-2xl font-semibold">{money(b.equity)}</span>
          <span className={cx("block text-sm font-medium", tone(b.pnl) || "text-soft")}>{money(b.pnl, true)} ({pct((b.pnl / b.budget) * 100, true, 1)})</span>
          <span className="mt-2 block text-sm text-faint">{about(b)}{b.open.length > 0 && ` Ahora: ${b.open.length} ${b.open.length === 1 ? "abierta" : "abiertas"}.`}</span>
          <InUse b={b} />
          {b.kind === "burst" && <span className="mt-1 flex justify-between gap-2 text-sm"><span className="text-soft">Retirado</span><span className="font-medium">{money(b.safe)}</span></span>}
          <span className="mt-1 flex justify-between gap-2 text-sm"><span className="text-soft">Costes</span><span className="font-medium">{money(b.fees + b.funding)}</span></span>
        </button>
      ))}
    </div>
  );
}

function Late({ bots }: { bots: AnyBot[] }) {
  const late = bots.filter((b) => b.late_since !== null);
  if (!late.length) return null;
  const since = Math.min(...late.map((b) => b.late_since!));
  return (
    <div className="mb-5">
      <Notice kind="warning">
        {late.length === 1 ? `El bot «${NAMES[late[0]!.id]}» lleva sin mirar el mercado` : "Hay bots que llevan sin mirar el mercado"} desde {shortDateTime(new Date(since * 1000).toISOString())}
        {late.length > 1 && `: ${late.map((b) => NAMES[b.id]).join(", ")}`}. Suele ser un corte de Internet o de Kraken, y vuelve solo cuando se arregla. Si dura más de una hora, reinicia la aplicación en el PC.
      </Notice>
    </div>
  );
}

const Picked = ({ b }: { b: AnyBot }) => (b.kind === "burst" ? <Turbo b={b} /> : <Bot b={b} />);

export default function BotPage() {
  const bots = useBots();
  const [which, setWhich] = useState<BotId>("turbo");
  return (
    <Page title="Bot automático" intro="Seis bots que operan solos, con dinero ficticio y precios reales. Pueden abrir y cerrar en cualquier segundo. Cada uno tiene su propio dinero y te cuenta por qué hace cada cosa.">
      <Result of={bots}>
        {(all) => (
          <>
            <Late bots={all} />
            <Compare bots={all} which={which} onChange={setWhich} />
            <Picked key={which} b={all.find((b) => b.id === which)!} />
            <div className="mt-5"><ForecastTest /></div>
          </>
        )}
      </Result>
    </Page>
  );
}
