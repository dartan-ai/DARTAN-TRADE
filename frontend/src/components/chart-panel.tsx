"use client";

import { SlidersHorizontal } from "lucide-react";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { useAccount, useAnalysis, useCandles, useSignals } from "@/lib/api";
import { fullDateTime, providerName } from "@/lib/format";
import { type Drawing, MAX_DRAWINGS, type Tool } from "@/lib/drawings";
import { usePref } from "@/lib/prefs";
import { TF_SECONDS } from "@/lib/live-bar";
import type { Timeframe } from "@/lib/types";
import { DEFAULT_STUDIES, OVERLAYS, PANES, type StudyId } from "./chart";
import { DrawingTools, HINTS } from "./drawing-tools";
import { LiveChange, LivePrice, SymbolSelect } from "./market";
import { cx, Empty, Loading, Notice, Result, TimeframePicker } from "./ui";

const NO_DRAWINGS: Record<string, Drawing[]> = {};
const EMPTY: Drawing[] = [];
const PriceChart = dynamic(() => import("./chart").then((m) => m.PriceChart), { ssr: false, loading: () => <Loading label="Preparando el gráfico" /> });

function Studies({ value, onChange }: { value: StudyId[]; onChange: (v: StudyId[]) => void }) {
  const flip = (id: StudyId) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  const group = (title: string, items: [string, string, string?][]) => (
    <fieldset>
      <legend className="mb-1.5 text-xs text-faint">{title}</legend>
      <div className="space-y-1">
        {items.map(([id, label, color]) => (
          <label key={id} className="flex cursor-pointer items-center gap-2 text-sm">
            <input type="checkbox" className="accent-(--color-brand)" checked={value.includes(id as StudyId)} onChange={() => flip(id as StudyId)} />
            {color && <span className="h-0.5 w-3" style={{ background: color }} aria-hidden />}
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
  return (
    <details className="relative" onKeyDown={(e) => e.key === "Escape" && e.currentTarget.removeAttribute("open")}>
      <summary className="flex h-9 list-none items-center gap-1.5 rounded-sm border border-line px-3 text-xs pointer-coarse:h-11 pointer-coarse:text-sm hover:bg-raised [&::-webkit-details-marker]:hidden">
        <SlidersHorizontal className="size-3.5" aria-hidden />
        Indicadores
      </summary>
      <div className="absolute right-0 z-20 mt-1 grid w-[min(20rem,calc(100vw-2.5rem))] grid-cols-2 gap-4 rounded-xl border border-line bg-raised p-4 shadow-xl shadow-black/40">
        {group("Sobre el precio", Object.entries(OVERLAYS).map(([k, v]) => [k, v.label, v.color]))}
        {group("Paneles", Object.entries(PANES))}
      </div>
    </details>
  );
}

export function ChartPanel({
  symbol, timeframe, onSymbol, onTimeframe, height = "h-[22rem] lg:h-[32rem]",
}: { symbol: string; timeframe: Timeframe; onSymbol: (s: string) => void; onTimeframe: (t: Timeframe) => void; height?: string }) {
  const [studies, setStudies] = usePref<StudyId[]>("studies", DEFAULT_STUDIES);
  const [saved, setSaved] = usePref<Record<string, Drawing[]>>("drawings", NO_DRAWINGS);
  const [tool, setTool] = useState<Tool | null>(null);
  const drawings = saved[symbol] ?? EMPTY;
  const keep = (list: Drawing[]) => setSaved({ ...saved, [symbol]: list.slice(-MAX_DRAWINGS) });
  useEffect(() => {
    if (!tool) return;
    const stop = (e: KeyboardEvent) => e.key === "Escape" && setTool(null);
    window.addEventListener("keydown", stop);
    return () => window.removeEventListener("keydown", stop);
  }, [tool]);
  const candles = useCandles(symbol, timeframe);
  const { refetch } = candles;
  // Al cerrar una vela se piden las nuevas, con segundo y medio de margen para que el exchange la publique.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const size = TF_SECONDS[timeframe] * 1000;
    const plan = () => {
      timer = setTimeout(() => {
        if (!document.hidden) refetch({ cancelRefetch: false });
        plan();
      }, size - (Date.now() % size) + 1500);
    };
    plan();
    return () => clearTimeout(timer);
  }, [refetch, timeframe]);
  const analysis = useAnalysis(symbol, timeframe);
  const signals = useSignals({ symbol, timeframe, limit: 100 });
  const account = useAccount();
  const position = useMemo(() => account.data?.positions.find((p) => p.symbol === symbol), [account.data, symbol]);
  return (
    <section className="min-w-0 rounded-2xl border border-line bg-panel" aria-label="Gráfico de precios">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-3 py-2">
        <div className="w-44">
          <SymbolSelect value={symbol} onChange={onSymbol} />
        </div>
        <div className="figures flex items-baseline gap-2">
          <LivePrice symbol={symbol} fallback={candles.data?.candles.at(-1)?.[4]} className="text-2xl font-semibold" />
          <LiveChange symbol={symbol} showBasis />
        </div>
        <div className="flex max-w-full flex-wrap items-center gap-2 sm:ml-auto">
          <TimeframePicker value={timeframe} onChange={onTimeframe} />
          <Studies value={studies} onChange={setStudies} />
          <DrawingTools tool={tool} count={drawings.length} onTool={setTool} onUndo={() => keep(drawings.slice(0, -1))} onClear={() => keep([])} />
        </div>
      </div>
      {tool && <p role="status" className="border-b border-line bg-brand/10 px-3 py-2 text-sm">{HINTS[tool]}</p>}
      {symbol ? (
        <Result of={candles}>
          {(d) => (
            <>
              {d.from_storage ? (
                <div className="p-2"><Notice kind="warning">Ningún proveedor responde. Estas velas están guardadas y la última cerró {d.quality.last_closed ? `el ${fullDateTime(d.quality.last_closed)}` : "hace tiempo"}.</Notice></div>
              ) : !d.quality.usable ? (
                <div className="p-2"><Notice kind="warning">La serie está {d.quality.stale ? "atrasada" : `incompleta: faltan ${d.quality.missing} velas`}. No genera señales.</Notice></div>
              ) : null}
              <PriceChart data={d} studies={studies} state={analysis.data?.state} signals={signals.data} position={position} className={cx(height, tool && "cursor-crosshair")}
                drawings={drawings} tool={tool} onDraw={(a, b) => { keep([...drawings, { id: crypto.getRandomValues(new Uint32Array(1))[0]!.toString(36), kind: b ? "line" : "level", a, b }]); setTool(null); }}
              />
              <p className={cx("border-t border-line px-3 py-1.5 text-xs", d.simulated ? "text-caution" : "text-faint")}>
                {d.simulated ? "Datos simulados" : `Datos reales de ${providerName(d.provider)}, mercado ${d.market}`}. La última vela puede seguir abierta. Hora local.
              </p>
            </>
          )}
        </Result>
      ) : (
        <Empty>Elige un activo para ver su gráfico.</Empty>
      )}
    </section>
  );
}
