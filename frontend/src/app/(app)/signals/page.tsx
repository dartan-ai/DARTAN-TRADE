"use client";

import { useRef, useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { SymbolSelect } from "@/components/market";
import { chartText, EvidenceScale, HigherTable, PlanTable, PointsTo, SignalGuide } from "@/components/reading";
import { cx, Empty, Notice, Page, Panel, Result } from "@/components/ui";
import { useSignals, useStatus } from "@/lib/api";
import { ago, fullDateTime, price, providerName } from "@/lib/format";
import type { Side } from "@/lib/types";

export default function SignalsPage() {
  const [symbol, setSymbol] = useState("");
  const [timeframe, setTimeframe] = useState("");
  const [direction, setDirection] = useState<Side | "">("");
  const [selected, setSelected] = useState<number | null>(null);
  const detail = useRef<HTMLDivElement>(null);
  const pick = (id: number) => {
    setSelected(id);
    // En pantallas estrechas el detalle queda debajo de la lista.
    if (!window.matchMedia("(min-width: 64rem)").matches) detail.current?.scrollIntoView({ block: "start" });
  };
  const signals = useSignals({ symbol, timeframe, direction, limit: 100 });
  const status = useStatus();
  const tfs = status.data?.scan_timeframes ?? [];
  const filtered = symbol || timeframe || direction;
  return (
    <Page
      title="Señales"
      intro={`La aplicación vigila tu lista${tfs.length ? ` en los gráficos de ${tfs.join(", ")}` : ""} y avisa cuando varias pistas apuntan al mismo lado. Una señal no es una predicción ni un consejo de compra.`}
      actions={
        <>
          <div className="w-40"><SymbolSelect value={symbol} onChange={setSymbol} optional="Todos los activos" /></div>
          <select aria-label="Gráfico" className="field w-auto!" value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
            <option value="">Todos los gráficos</option>
            {tfs.map((t) => <option key={t}>{t}</option>)}
          </select>
          <select aria-label="Dirección" className="field w-auto!" value={direction} onChange={(e) => setDirection(e.target.value as Side | "")}>
            <option value="">Subida y bajada</option>
            <option value="long">Apuntan a subida</option>
            <option value="short">Apuntan a bajada</option>
          </select>
        </>
      }
    >
      <SignalGuide />
      <Result of={signals}>
        {(rows) => {
          if (!rows.length)
            return <Panel><Empty>{filtered ? "Ninguna señal coincide con los filtros." : "Todavía no hay señales. Pueden tardar horas: el sistema solo avisa cuando varias pistas coinciden."}</Empty></Panel>;
          const s = rows.find((r) => r.id === selected) ?? rows[0]!;
          return (
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_26rem]">
              <Panel title={`${rows.length} ${rows.length === 1 ? "señal" : "señales"}`} flush>
                <div className="overflow-x-auto">
                  <table className="grid-table">
                    <thead><tr><th>Activo</th><th>Hacia dónde</th><th className="num">Puntos de 100</th><th className="num">Precio</th><th>Qué ha pasado</th><th>Cuándo</th></tr></thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.id} className={cx("cursor-pointer hover:bg-raised/60", r.id === s.id && "bg-raised")} onClick={() => pick(r.id)}>
                          <td><button type="button" aria-pressed={r.id === s.id}><AssetName symbol={r.symbol} /></button> <span className="text-faint">{r.timeframe}</span></td>
                          <td><PointsTo side={r.direction} /></td>
                          <td className="num">{r.score}</td>
                          <td className="num">{price(r.price)}</td>
                          <td className="min-w-64 whitespace-normal! text-soft" title={r.triggers[0]}>{r.plain.happened[0]}</td>
                          <td className="text-faint" title={fullDateTime(r.closed_at)}>{ago(r.closed_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
              <div ref={detail} className="min-w-0 scroll-mt-18 lg:sticky lg:top-19">
              <Panel title={`${s.symbol}, ${chartText(s.timeframe)}`} aside={<PointsTo side={s.direction} />}>
                <div className="space-y-4 text-sm">
                  <div className="space-y-2">
                    <p className="font-semibold">{s.plain.headline}</p>
                    <ul className="space-y-1">{s.plain.happened.map((h, i) => <li key={h}>{h} <span className="text-xs text-faint">({s.triggers[i]})</span></li>)}</ul>
                    <p className="text-soft">{s.plain.score}</p>
                    <Notice kind="warning">{s.plain.note}</Notice>
                  </div>
                  <EvidenceScale evidence={s.evidence} score={s.score} side={s.direction} />
                  {s.plan && <div className="border-t border-line pt-3"><PlanTable plan={s.plan} symbol={s.symbol} side={s.direction} signalId={s.id} /></div>}
                  <div className="border-t border-line pt-3">
                    <h3 className="mb-1.5 font-semibold">Qué puede salir mal</h3>
                    <ul className="list-disc space-y-1 pl-4 text-xs text-soft">{s.risks.map((r) => <li key={r}>{r}</li>)}</ul>
                  </div>
                  <div className="border-t border-line pt-3"><h3 className="mb-1.5 font-semibold">Qué hace el precio a más largo plazo</h3><HigherTable rows={s.higher} /></div>
                  <p className="text-xs text-faint">Generada el {fullDateTime(s.created_at)} con {s.simulated ? "datos simulados" : `datos de ${providerName(s.provider)}, ${s.market}`}.</p>
                </div>
              </Panel>
              </div>
            </div>
          );
        }}
      </Result>
    </Page>
  );
}
