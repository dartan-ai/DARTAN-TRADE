"use client";

import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { SymbolSelect } from "@/components/market";
import { EvidenceScale, HigherTable, PlanTable } from "@/components/reading";
import { cx, Empty, Page, Panel, Result, SideTag } from "@/components/ui";
import { useSignals, useStatus } from "@/lib/api";
import { ago, fullDateTime, price, providerName } from "@/lib/format";
import type { Side } from "@/lib/types";

export default function SignalsPage() {
  const [symbol, setSymbol] = useState("");
  const [timeframe, setTimeframe] = useState("");
  const [direction, setDirection] = useState<Side | "">("");
  const [selected, setSelected] = useState<number | null>(null);
  const signals = useSignals({ symbol, timeframe, direction, limit: 100 });
  const status = useStatus();
  const tfs = status.data?.scan_timeframes ?? [];
  const filtered = symbol || timeframe || direction;
  return (
    <Page
      title="Trading Signals"
      intro={`El sistema revisa tu lista al cierre de cada vela${tfs.length ? ` de ${tfs.join(", ")}` : ""}. Una señal exige un disparador, tres familias de evidencia y que las temporalidades superiores no la contradigan.`}
      actions={
        <>
          <div className="w-40"><SymbolSelect value={symbol} onChange={setSymbol} optional="Todos los activos" /></div>
          <select aria-label="Temporalidad" className="field w-auto!" value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
            <option value="">Toda temporalidad</option>
            {tfs.map((t) => <option key={t}>{t}</option>)}
          </select>
          <select aria-label="Dirección" className="field w-auto!" value={direction} onChange={(e) => setDirection(e.target.value as Side | "")}>
            <option value="">Ambas direcciones</option>
            <option value="long">Alcistas</option>
            <option value="short">Bajistas</option>
          </select>
        </>
      }
    >
      <Result of={signals}>
        {(rows) => {
          if (!rows.length)
            return <Panel><Empty>{filtered ? "Ninguna señal coincide con los filtros." : "Todavía no hay señales. Pueden tardar horas: el sistema solo avisa cuando varias evidencias coinciden."}</Empty></Panel>;
          const s = rows.find((r) => r.id === selected) ?? rows[0]!;
          return (
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_26rem]">
              <Panel title={`${rows.length} ${rows.length === 1 ? "señal" : "señales"}`} flush>
                <div className="overflow-x-auto">
                  <table className="grid-table">
                    <thead><tr><th>Activo</th><th>Dirección</th><th className="num">Confluencia</th><th className="num">Precio</th><th>Disparador</th><th>Cierre de vela</th></tr></thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.id} className={cx("cursor-pointer hover:bg-raised/60", r.id === s.id && "bg-raised")} onClick={() => setSelected(r.id)}>
                          <td><button type="button" aria-pressed={r.id === s.id}><AssetName symbol={r.symbol} /></button> <span className="text-faint">{r.timeframe}</span></td>
                          <td><SideTag side={r.direction} /></td>
                          <td className="num">{r.score}</td>
                          <td className="num">{price(r.price)}</td>
                          <td className="text-soft">{r.triggers[0]}</td>
                          <td className="text-faint" title={fullDateTime(r.closed_at)}>{ago(r.closed_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
              <Panel title={`${s.symbol} en ${s.timeframe}`} aside={<SideTag side={s.direction} />} className="lg:sticky lg:top-17">
                <div className="space-y-4 text-sm">
                  <p>{s.summary}</p>
                  <EvidenceScale evidence={s.evidence} score={s.score} side={s.direction} />
                  {s.plan && <div className="border-t border-line pt-3"><PlanTable plan={s.plan} symbol={s.symbol} side={s.direction} signalId={s.id} /></div>}
                  <div className="border-t border-line pt-3">
                    <h3 className="mb-1.5 font-semibold">Factores de riesgo</h3>
                    <ul className="list-disc space-y-1 pl-4 text-xs text-soft">{s.risks.map((r) => <li key={r}>{r}</li>)}</ul>
                  </div>
                  <div className="border-t border-line pt-3"><HigherTable rows={s.higher} /></div>
                  <p className="text-xs text-faint">Generada el {fullDateTime(s.created_at)} con {s.simulated ? "datos simulados" : `datos de ${providerName(s.provider)}, ${s.market}`}.</p>
                </div>
              </Panel>
            </div>
          );
        }}
      </Result>
    </Page>
  );
}
