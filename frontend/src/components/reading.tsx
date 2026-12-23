"use client";

import Link from "next/link";
import { pct, price } from "@/lib/format";
import type { Evidence, HigherRow, Plan, Side } from "@/lib/types";
import { cx, TrendTag } from "./ui";

const TF_TEXT: Record<string, string> = { "1m": "1 minuto", "5m": "5 minutos", "15m": "15 minutos", "30m": "30 minutos", "1h": "1 hora", "4h": "4 horas", "1d": "1 día", "1w": "1 semana" };
export const chartText = (tf: string) => `gráfico de ${TF_TEXT[tf] ?? tf}`;

export function PointsTo({ side }: { side: Side }) {
  return <TrendTag direction={side === "long" ? "up" : "down"}>{side === "long" ? "Apunta a subida" : "Apunta a bajada"}</TrendTag>;
}

/** Glosario breve para quien no sabe de trading. */
export function SignalGuide() {
  return (
    <details className="rounded-2xl border border-line bg-panel px-4 py-1 text-sm lg:px-5">
      <summary className="min-h-11 content-center text-base font-semibold">Cómo leer un aviso, sin saber de trading</summary>
      <dl className="mb-4 mt-2 grid gap-x-8 gap-y-4 text-soft md:grid-cols-2 [&_dt]:font-semibold [&_dt]:text-ink">
        <div><dt>Qué es una señal</dt><dd>La aplicación mira cinco pistas sobre el precio. Cuando el precio hace un cambio reciente y al menos tres apuntan al mismo lado, te avisa. No sabe lo que va a pasar.</dd></div>
        <div><dt>Los puntos de 100</dt><dd>Cuánto coinciden las pistas entre sí. Unas pesan más que otras y las que van en contra restan. Avisa desde 60, así que 60 es la coincidencia más floja, no un 60 % de probabilidad de acertar.</dd></div>
        <div><dt>Apunta a subida (alcista) o a bajada (bajista)</dt><dd>Hacia dónde se inclinan las pistas ahora mismo. El precio puede hacer lo contrario.</dd></div>
        <div><dt>Gráfico de 1 hora, 4 horas, 1 día</dt><dd>Cada cuánto tiempo se mira el precio. El de 1 hora mira cómo cambia hora a hora; el de 1 día, día a día.</dd></div>
        <div><dt>Límite de pérdida (stop) y objetivo</dt><dd>Los dos precios a los que se cerraría la operación: uno para no perder más y otro para recoger la ganancia. Son referencias, no previsiones.</dd></div>
        <div><dt>Qué hacer con un aviso</dt><dd>Nada es obligatorio. Al probarlos con datos del pasado, los avisos de subida perdieron dinero en los seis casos medidos. Úsalos para aprender con la cuenta simulada, no con dinero real.</dd></div>
      </dl>
    </details>
  );
}

/** Balanza de evidencias: lo que apoya la lectura crece a la derecha y lo que la contradice, a la izquierda. */
export function EvidenceScale({ evidence, score, side }: { evidence: Evidence[]; score: number; side: "long" | "short" }) {
  const color = side === "long" ? "bg-up" : "bg-[#e5484d]";
  const max = Math.max(...evidence.map((e) => e.weight));
  return (
    <div>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <span className="figures whitespace-nowrap">
          <span className="text-3xl font-semibold">{score}</span>
          <span className="ml-1 text-sm text-faint">de 100</span>
        </span>
        <span className="text-right text-xs text-faint">
          Cuánto coinciden las pistas de {side === "long" ? "subida" : "bajada"}
          <br />
          No es la probabilidad de acertar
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
              <p className="mt-1 text-sm text-soft">
                <strong className="font-semibold text-ink">{e.plain_label}</strong>
                {e.verdict === "neutral" ? " (no aclara nada)" : e.verdict === "for" ? " (a favor)" : " (en contra)"}: {e.plain}
              </p>
              <p className="text-2xs text-faint">{e.label}: {e.detail}</p>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function HigherTable({ rows }: { rows: HigherRow[] }) {
  if (!rows.length) return <p className="text-sm text-faint">No hay un gráfico de plazo más largo con el que comparar.</p>;
  return (
    <ul className="space-y-1.5 text-sm">
      {rows.map((h) => (
        <li key={h.timeframe} className="flex items-center gap-3">
          <span className="w-20 font-semibold">{TF_TEXT[h.timeframe] ?? h.timeframe}</span>
          <span>
            <TrendTag direction={h.direction}>{h.direction && { up: "Subiendo", down: "Bajando", range: "Sin rumbo claro" }[h.direction]}</TrendTag>
          </span>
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
          <dt className="text-xs text-faint">Precio al avisar</dt>
          <dd className="font-semibold">{price(plan.entry)}</dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Límite de pérdida, a un {pct(plan.stop_pct, false, 1)}</dt>
          <dd className="font-semibold">{price(plan.stop_loss)}</dd>
        </div>
        <div>
          <dt className="text-xs text-faint">Objetivo</dt>
          <dd className="font-semibold">{price(plan.take_profit)}</dd>
        </div>
      </dl>
      <p className="text-xs text-faint">
        El límite de pérdida es el precio al que se cerraría la operación para no perder más. El objetivo es una referencia, no una previsión. El precio puede haber cambiado desde el aviso. Método: {plan.method}.
      </p>
      {side === "long" && (
        <Link href={`/paper-trading?${q}`} className="inline-flex h-10 items-center rounded-sm bg-brand px-4 text-sm font-semibold text-on-brand transition-colors hover:bg-brand-hover active:opacity-75 pointer-coarse:h-12 pointer-coarse:text-base">
          Practicar con dinero simulado
        </Link>
      )}
    </div>
  );
}
