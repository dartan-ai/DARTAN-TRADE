"use client";

import { Check, X } from "lucide-react";
import type { ReactNode } from "react";
import { AssetName } from "@/components/asset-logo";
import { cx, Empty, Notice, Panel, Toggle } from "@/components/ui";
import { ago, base, pct, price, shortDateTime } from "@/lib/format";
import type { BotBase } from "@/lib/types";

function Coin({ b, c, calm }: { b: BotBase; c: BotBase["now"]["coins"][number]; calm: boolean }) {
  const held = b.open.some((p) => p.symbol === c.symbol);
  const missing = b.needed - c.score;
  const daily = b.readings.find((r) => r.symbol === c.symbol);
  const [text, cls] = held ? ["Comprada", "text-up"] : missing > 0 ? [missing === 1 ? "Le falta 1" : `Le faltan ${missing}`, "text-soft"] : calm ? ["Cumple", "text-up"] : ["Espera a Bitcoin", "text-caution"];
  return (
    <li className="border-b border-line/60 last:border-b-0">
      <details>
        <summary className="flex min-h-12 list-none items-center gap-3 px-4 py-2 hover:bg-raised/60 lg:px-5 [&::-webkit-details-marker]:hidden">
          <span className="w-20 shrink-0"><AssetName symbol={c.symbol} short /></span>
          <span className="flex shrink-0 gap-1" role="img" aria-label={`Cumple ${c.score} de ${c.checks.length} condiciones`}>
            {c.checks.map((k) => <span key={k.key} className={cx("h-2 w-3.5 rounded-full", k.ok ? "bg-up" : "bg-raised")} />)}
          </span>
          <span className="figures ml-auto text-right">
            <span className={cx("block text-sm font-medium", cls)}>{text}</span>
            <span className="block text-xs text-faint">{price(c.price)}</span>
          </span>
        </summary>
        <div className="space-y-2 px-4 pb-4 text-sm lg:px-5">
          <ul className="space-y-1 text-soft">
            {c.checks.map((k) => (
              <li key={k.key} className="flex items-start gap-2">
                {k.ok ? <Check className="mt-0.5 size-4 shrink-0 text-up" aria-label="Se cumple" /> : <X className="mt-0.5 size-4 shrink-0 text-faint" aria-label="No se cumple" />}
                {k.text}
              </li>
            ))}
          </ul>
          {daily && <p><span className="text-soft">Su última decisión: </span>{daily.text}</p>}
          {daily && daily.move_pct !== null && <p className="text-soft">La IA calcula que en una semana puede moverse un {pct(daily.move_pct, false, 1)}. No sabe hacia dónde.</p>}
        </div>
      </details>
    </li>
  );
}

export function Watching({ b }: { b: BotBase }) {
  const { now } = b;
  if (now.at === null) return <Panel title="Qué ve ahora mismo" flush><Empty>Está mirando los precios. La primera vez tarda alrededor de un minuto.</Empty></Panel>;
  const calm = (now.leader ?? 0) >= now.leader_needed;
  const ready = now.coins.filter((c) => c.score >= b.needed).length;
  const btc = base(now.coins.find((c) => c.symbol.startsWith("BTC/"))?.symbol ?? "BTC");
  return (
    <Panel title="Qué ve ahora mismo" aside={`Ha mirado ${ago(now.at)}`} flush>
      <p className="border-b border-line/60 px-4 py-3 text-sm lg:px-5">
        {ready ? `${ready === 1 ? "Una cumple" : `${ready} cumplen`} las ${b.needed} condiciones que pide. ` : `Ninguna cumple las ${b.needed} condiciones que pide para comprar. `}
        <span className="text-soft">{calm ? "Bitcoin acompaña." : `Además, ${btc} cumple ${now.leader} de 4 y necesita ${now.leader_needed}: mientras cae, no compra nada.`}</span>
      </p>
      <ul>{now.coins.map((c) => <Coin key={c.symbol} b={b} c={c} calm={calm} />)}</ul>
    </Panel>
  );
}

export function Diary({ b }: { b: BotBase }) {
  if (!b.diary.length) return <Empty>Aquí contará cada cosa que haga y por qué.</Empty>;
  return (
    <ul className="max-h-96 overflow-y-auto">
      {b.diary.map((d, i) => (
        <li key={`${d.at}-${i}`} className="border-b border-line/60 px-4 py-3 text-sm last:border-b-0 lg:px-5">
          <p className={d.kind === "wait" ? "text-soft" : d.kind === "liquidated" ? "text-down" : undefined}>{d.text}</p>
          <p className="mt-0.5 text-xs text-faint">{shortDateTime(d.at)}</p>
        </li>
      ))}
    </ul>
  );
}

export function MinuteSwitch({ checked, busy, error, onChange, children }: { checked: boolean; busy: boolean; error?: string; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <div className="mt-5 border-t border-line pt-4">
      <div className="flex items-center justify-between gap-4">
        <span className="font-medium">Comprar en cualquier minuto</span>
        <Toggle checked={checked} label="Comprar en cualquier minuto" disabled={busy} onChange={onChange} />
      </div>
      <p className="mt-2 text-sm text-soft">Encendido, compra en cuanto se cumplen las condiciones. Apagado, espera al cierre del día. {children}</p>
      <p className="mt-2 text-sm text-soft">En los dos casos, el límite de pérdida se vigila siempre, y vender porque la subida se acaba solo lo decide al cierre del día. Vender también al minuto dio menos dinero con sus 12 criptomonedas.</p>
      {error && <div className="mt-3"><Notice kind="error">{error}</Notice></div>}
    </div>
  );
}
