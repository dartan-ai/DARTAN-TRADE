"use client";

import Link from "next/link";
import { pct, price } from "@/lib/format";
import type { Evidence, HigherRow, Plan } from "@/lib/types";
import { cx, TrendTag } from "./ui";

/** Balanza de evidencias: lo que apoya la lectura crece a la derecha y lo que la contradice, a la izquierda. */
export function EvidenceScale({ evidence, score, side }: { evidence: Evidence[]; score: number; side: "long" | "short" }) {
  const color = side === "long" ? "bg-up" : "bg-[#e5484d]";
  const max = Math.max(...evidence.map((e) => e.weight));
  return (
    <div>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <span className="figures">
          <span className="text-3xl font-semibold">{score}</span>
          <span className="ml-1 text-sm text-faint">de 100</span>
        </span>
        <span className="text-right text-xs text-faint">
          Confluencia {side === "long" ? "alcista" : "bajista"}
          <br />
          No es una probabilidad de acierto
        </span>
      </div>
      <div className="grid grid-cols-2 pb-1 text-2xs text-faint">
        <span className="pr-2 text-right">En contra</span>
        <span className="pl-2">A favor</span>
      </div>
      <ul className="space-y-2.5">
        {evidence.map((e) => {
          const width = `${(e.weight / max) * 100}%`;
          return (
            <li key={e.family}>
              <div className="grid grid-cols-2 items-center" aria-hidden>
                <div className="flex h-2 justify-end border-r border-faint">
                  {e.verdict === "against" && <span className="h-full rounded-l-sm bg-caution" style={{ width }} />}
                </div>
                <div className="flex h-2">{e.verdict === "for" && <span className={cx("h-full rounded-r-sm", color)} style={{ width }} />}</div>
              </div>
              <p className="mt-1 text-xs text-soft">
                <strong className="font-semibold text-ink">{e.label}</strong>
                {e.verdict === "neutral" ? " (neutral)" : e.verdict === "for" ? " (a favor)" : " (en contra)"}: {e.detail}
              </p>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function HigherTable({ rows }: { rows: HigherRow[] }) {
  if (!rows.length) return <p className="text-sm text-faint">No hay temporalidades superiores que contrastar.</p>;
  return (
    <ul className="space-y-1.5 text-sm">
      {rows.map((h) => (
        <li key={h.timeframe} className="flex items-center justify-between gap-3">
          <span className="w-10 font-semibold">{h.timeframe}</span>
          <span className="flex-1">
            <TrendTag direction={h.direction}>{h.label}</TrendTag>
          </span>
          <span className="text-xs text-faint">{h.phase}</span>
        </li>
      ))}
    </ul>
  );
}

export function PlanTable({ plan, symbol, side, signalId }: { plan: Plan; symbol: string; side: "long" | "short"; signalId?: number }) {
  const q = new URLSearchParams({ symbol, stop: String(plan.stop_loss), target: String(plan.take_profit) });
  if (signalId) q.set("signal", String(signalId));
  return (
    <div className="space-y-3">
      <dl className="figures grid grid-cols-3 gap-2 text-sm">
        <div>
          <dt className="text-xs text-faint">Referencia</dt>
          <dd className="font-semibold">{price(plan.entry)}</dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Stop ({pct(plan.stop_pct, false, 1)})</dt>
          <dd className="font-semibold">{price(plan.stop_loss)}</dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Objetivo</dt>
          <dd className="font-semibold">{price(plan.take_profit)}</dd>
        </div>
      </dl>
      <p className="text-xs text-faint">{plan.method}. El precio puede haber cambiado desde el cierre de la vela.</p>
      {side === "long" && (
        <Link href={`/paper-trading?${q}`} className="inline-flex h-8 items-center rounded-sm bg-info-deep px-3 text-xs font-medium text-white hover:bg-[#2a6fca]">
          Preparar en Paper Trading
        </Link>
      )}
    </div>
  );
}
