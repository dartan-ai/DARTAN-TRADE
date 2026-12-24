"use client";

import { FileText } from "lucide-react";
import { useState } from "react";
import { AssetLogo } from "@/components/asset-logo";
import { Insight } from "@/components/insight";
import { SymbolSelect } from "@/components/market";
import { Training } from "@/components/training";
import { Button, cx, Empty, Notice, Page, Panel, Result, TimeframePicker } from "@/components/ui";
import { api, useAction, useInsight, useInsights } from "@/lib/api";
import { ago, fullDateTime } from "@/lib/format";
import { useSelection } from "@/lib/selection";
import type { InsightRow, Timeframe } from "@/lib/types";

const FRAMES: Timeframe[] = ["15m", "1h", "4h", "1d"];
const STATUS = { running: "En marcha", done: "", failed: "Falló", cancelled: "Cancelado" };

function Previous({ rows, selected, onSelect }: { rows: InsightRow[]; selected: number | null; onSelect: (r: InsightRow) => void }) {
  return (
    <div className="flex gap-2 overflow-x-auto pb-1" role="group" aria-label="Análisis anteriores">
      {rows.slice(0, 20).map((r) => (
        <button key={r.id} type="button" aria-pressed={r.id === selected} onClick={() => onSelect(r)} className={cx("shrink-0 rounded-sm border px-3 py-1.5 text-left text-xs", r.id === selected ? "border-info bg-raised" : "border-line hover:bg-raised")}>
          <strong className="inline-flex items-center gap-1.5 font-semibold"><AssetLogo symbol={r.symbol} size={16} />{r.symbol} {r.timeframe}</strong> <span className="text-faint">{STATUS[r.status] || ago(r.created_at)}</span>
        </button>
      ))}
    </div>
  );
}

export default function IntelligencePage() {
  const selection = useSelection();
  const list = useInsights();
  const [choice, setChoice] = useState<{ symbol?: string; tf?: Timeframe; id?: number }>({});
  const latest = list.data?.[0];
  const symbol = choice.symbol ?? latest?.symbol ?? selection.symbol;
  const tf = choice.tf ?? latest?.timeframe ?? "4h";
  // Sin elección expresa se muestra el último análisis de ese activo y temporalidad.
  const id = choice.id ?? list.data?.find((r) => r.symbol === symbol && r.timeframe === tf)?.id ?? null;
  const detail = useInsight(id);
  const running = !!list.data?.some((r) => r.status === "running");
  const launch = useAction(() => api<{ id: number }>("/intelligence", { method: "POST", body: { symbol, timeframe: tf } }), ["insights"], (r) => setChoice({ symbol, tf, id: r.id }));
  const cancel = useAction((run: number) => api(`/intelligence/${run}/cancel`, { method: "POST" }), ["insights", "insight"]);
  return (
    <Page
      title="Análisis con IA"
      intro="Modelos que describen el mercado y miden cuánto se equivocan. Solo se publica una predicción si mejora una referencia sencilla con datos que el modelo no había visto."
      actions={
        <>
          <div className="w-36"><SymbolSelect value={symbol} onChange={(s) => setChoice({ symbol: s, tf })} /></div>
          <TimeframePicker value={tf} options={FRAMES} onChange={(t) => setChoice({ symbol, tf: t })} />
          <Button variant="primary" busy={launch.isPending} disabled={running || !symbol} onClick={() => launch.mutate(undefined)}>{running ? "Hay un análisis en marcha" : "Analizar"}</Button>
        </>
      }
    >
      {launch.error && <Notice kind="error">{launch.error.message}</Notice>}
      <Result of={list}>
        {(rows) => (
          <>
            {rows.length > 0 && <Previous rows={rows} selected={id} onSelect={(r) => setChoice({ symbol: r.symbol, tf: r.timeframe, id: r.id })} />}
            {id === null ? (
              <Panel><Empty>No hay ningún análisis de {symbol} en {tf}. Pulsa Analizar: la primera vez se descarga el histórico y puede tardar unos minutos.</Empty></Panel>
            ) : (
              <Result of={detail}>
                {(d) => (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h2 className="text-base font-semibold">{d.symbol} en {d.timeframe} {d.result && <span className="font-normal text-soft">con velas hasta el {fullDateTime(d.result.data.to)}</span>}</h2>
                      {d.status === "done" && <a href={`/api/intelligence/${d.id}/report`} download className="inline-flex h-10 items-center gap-1.5 rounded-sm border pointer-coarse:h-12 border-line px-3.5 text-sm font-medium hover:bg-raised"><FileText className="size-4" aria-hidden /> Informe</a>}
                    </div>
                    {d.status === "running" && (
                      <Panel title={d.phase ?? "Preparando"} aside={<Button small busy={cancel.isPending} onClick={() => cancel.mutate(d.id)}>Cancelar</Button>}>
                        <div role="progressbar" aria-label="Avance del análisis" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((d.progress ?? 0) * 100)} className="h-1.5 rounded-sm bg-raised">
                          <div className="h-full rounded-sm bg-info transition-[width]" style={{ width: `${(d.progress ?? 0) * 100}%` }} />
                        </div>
                        <p className="mt-3 text-sm text-soft">Puedes cambiar de pantalla: el análisis sigue en el servidor.</p>
                      </Panel>
                    )}
                    {d.status === "failed" && <Notice kind="error">{d.error}</Notice>}
                    {d.status === "cancelled" && <Notice>El análisis se canceló antes de terminar.</Notice>}
                    {d.status === "done" && <Insight key={d.id} d={d} />}
                  </>
                )}
              </Result>
            )}
          </>
        )}
      </Result>
      <Training />
    </Page>
  );
}
