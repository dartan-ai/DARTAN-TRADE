"use client";

import { Download, FileText } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AssetLogo } from "@/components/asset-logo";
import { BacktestResult, METHODS, VerdictTag } from "@/components/backtest";
import { SymbolSelect } from "@/components/market";
import { Button, cx, Empty, Field, Loading, Notice, Page, Panel, Result, TimeframePicker } from "@/components/ui";
import { api, useAccount, useAction, useBacktest, useBacktests, useRisk, useStrategies } from "@/lib/api";
import { ago, day, editable, parseAmount, parseDecimal, pct } from "@/lib/format";
import { useSelection } from "@/lib/selection";
import type { BacktestRow, Method, StrategyInfo, Timeframe } from "@/lib/types";

const FRAMES: Timeframe[] = ["15m", "30m", "1h", "4h", "1d"];
const YEARS: Partial<Record<Timeframe, number>> = { "15m": 1, "30m": 2, "1h": 3, "4h": 6, "1d": 9 };
const since = (tf: Timeframe) => {
  const d = new Date();
  d.setUTCFullYear(d.getUTCFullYear() - (YEARS[tf] ?? 2));
  return d.toISOString().slice(0, 10);
};
const LINK = "inline-flex h-10 items-center gap-1.5 rounded-sm border pointer-coarse:h-12 border-line px-3.5 text-sm font-medium hover:bg-raised";

function Form({ catalog, running, onStart }: { catalog: StrategyInfo[]; running: boolean; onStart: (id: number) => void }) {
  const asked = useSearchParams().get("strategy");
  const selection = useSelection();
  const account = useAccount();
  const risk = useRisk();
  const only = catalog.find((s) => s.key === asked);
  const [symbol, setSymbol] = useState("");
  const [tf, setTf] = useState<Timeframe>(only?.config?.timeframe ?? "4h");
  const [start, setStart] = useState(() => since(only?.config?.timeframe ?? "4h"));
  const [end, setEnd] = useState("");
  const [method, setMethod] = useState<Method>("walk_forward");
  const [chosen, setChosen] = useState<string[]>(only ? [only.key] : catalog.map((s) => s.key));
  const [costs, setCosts] = useState({ capital: "10000", fee: "", slippage: "", spread: "5", risk: "", exposure: "" });
  const market = symbol || selection.symbol;
  const usable = catalog.filter((s) => chosen.includes(s.key) && s.timeframes.includes(tf));
  const capital = parseDecimal(costs.capital), spread = parseAmount(costs.spread);
  const optional = { fee_pct: parseAmount(costs.fee), slippage_bps: parseAmount(costs.slippage), risk_per_trade_pct: parseDecimal(costs.risk), max_exposure_pct: parseDecimal(costs.exposure) };
  const wrong = capital === null || spread === null || (costs.fee !== "" && optional.fee_pct === null) || (costs.slippage !== "" && optional.slippage_bps === null) || (costs.risk !== "" && optional.risk_per_trade_pct === null) || (costs.exposure !== "" && optional.max_exposure_pct === null);
  const launch = useAction(
    () =>
      api<{ id: number }>("/backtests", {
        method: "POST",
        body: {
          symbol: market, timeframe: tf, method, start, end: end || null, capital, spread_bps: spread, ...optional,
          strategies: Object.fromEntries(usable.map((s) => [s.key, s.config?.params ?? {}])),
        },
      }),
    ["backtests"],
    (r) => onStart(r.id),
  );
  const cost = (k: keyof typeof costs, label: string, placeholder?: string) => (
    <Field label={label}>{(id) => <input id={id} className="field" inputMode="decimal" placeholder={placeholder} value={costs[k]} onChange={(e) => setCosts({ ...costs, [k]: e.target.value })} />}</Field>
  );
  return (
    <Panel title="Nueva prueba">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); launch.mutate(undefined); }}>
        <Field label="Activo">{(id) => <SymbolSelect id={id} value={market} onChange={setSymbol} />}</Field>
        <div>
          <p className="mb-1 text-xs font-medium text-soft">Temporalidad</p>
          <TimeframePicker value={tf} options={FRAMES} onChange={(t) => { setTf(t); setStart(since(t)); }} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Desde">{(id) => <input id={id} type="date" required className="field" value={start} max={end || undefined} onChange={(e) => setStart(e.target.value)} />}</Field>
          <Field label="Hasta" hint="Vacío: ayer">{(id) => <input id={id} type="date" className="field" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />}</Field>
        </div>
        <Field label="Método" hint={METHODS[method].hint}>
          {(id) => <select id={id} className="field" value={method} onChange={(e) => setMethod(e.target.value as Method)}>{Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select>}
        </Field>
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-soft">Estrategias</legend>
          <div className="space-y-1.5">
            {catalog.map((s) => {
              const fits = s.timeframes.includes(tf);
              return (
                <label key={s.key} className={cx("flex items-center gap-2 text-sm", !fits && "text-faint")}>
                  <input type="checkbox" className="size-4 accent-brand" disabled={!fits} checked={fits && chosen.includes(s.key)} onChange={(e) => setChosen(e.target.checked ? [...chosen, s.key] : chosen.filter((k) => k !== s.key))} />
                  {s.name}
                  {!fits && <span className="text-xs">no admite {tf}</span>}
                </label>
              );
            })}
          </div>
          <p className="mt-2 text-xs text-faint">Se usan los parámetros guardados en Estrategias.{method !== "fixed" && " Los que tienen rejilla se eligen solos en cada periodo de entrenamiento."}</p>
        </fieldset>
        <details className="border-t border-line pt-3">
          <summary className="text-sm text-soft hover:text-ink">Capital, costes y riesgo</summary>
          <div className="mt-3 grid grid-cols-2 gap-3">
            {cost("capital", "Capital inicial")}
            {cost("fee", "Comisión (%)", account.data && editable(account.data.fee_pct))}
            {cost("slippage", "Deslizamiento (pb)", account.data && editable(account.data.slippage_bps))}
            {cost("spread", "Spread supuesto (pb)")}
            {cost("risk", "Riesgo por operación (%)", risk.data && editable(risk.data.settings.risk_per_trade_pct))}
            {cost("exposure", "Exposición máxima (%)", risk.data && editable(risk.data.settings.max_asset_exposure_pct))}
          </div>
          <p className="mt-2 text-xs text-faint">Lo que dejes vacío sale de tu cuenta simulada y de Límites de riesgo.</p>
        </details>
        {wrong && <Notice kind="error">Revisa capital, costes y riesgo: usa números sin separador de miles.</Notice>}
        {launch.error && <Notice kind="error">{launch.error.message}</Notice>}
        <Button type="submit" variant="primary" className="w-full" busy={launch.isPending} disabled={running || wrong || !market || !start || !usable.length}>
          {running ? "Hay una prueba en marcha" : usable.length > 1 ? `Comparar ${usable.length} estrategias` : "Probar estrategia"}
        </Button>
      </form>
    </Panel>
  );
}

const STATUS = { running: "En marcha", done: "", failed: "Falló", cancelled: "Cancelada" };

function History({ rows, selected, onSelect }: { rows: BacktestRow[]; selected: number | null; onSelect: (id: number) => void }) {
  if (!rows.length) return <Empty>Todavía no hay pruebas.</Empty>;
  return (
    <ul className="max-h-96 overflow-y-auto">
      {rows.map((r) => {
        const all = Object.values(r.summary ?? {});
        return (
          <li key={r.id} className="border-b border-line/60 last:border-b-0">
            <button type="button" aria-pressed={r.id === selected} onClick={() => onSelect(r.id)} className={cx("w-full px-4 py-2.5 text-left text-sm hover:bg-raised/60", r.id === selected && "bg-raised shadow-[inset_2px_0_0_var(--color-info)]")}>
              <span className="flex justify-between gap-2"><strong className="inline-flex items-center gap-1.5 font-semibold"><AssetLogo symbol={r.symbol} size={16} />{r.symbol} {r.timeframe}</strong><span className="text-xs text-faint">{ago(r.created_at)}</span></span>
              <span className="mt-0.5 flex justify-between gap-2 text-xs text-soft">
                <span>{METHODS[r.method].label}, {all.length === 1 ? all[0]!.name : all.length ? `${all.length} estrategias` : STATUS[r.status]}</span>
                {all.length === 1 && <span className="figures">{pct(all[0]!.total_return, true)}</span>}
              </span>
              {all.length === 1 && <span className="text-xs"><VerdictTag level={all[0]!.level} title={all[0]!.title} /></span>}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Workbench({ catalog }: { catalog: StrategyInfo[] }) {
  const list = useBacktests();
  const [picked, setPicked] = useState<number | null>(null);
  const id = picked ?? list.data?.[0]?.id ?? null;
  const detail = useBacktest(id);
  const cancel = useAction((run: number) => api(`/backtests/${run}/cancel`, { method: "POST" }), ["backtests", "backtest"]);
  const running = !!list.data?.some((r) => r.status === "running");
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[21rem_minmax(0,1fr)]">
      <div className="space-y-4">
        <Form catalog={catalog} running={running} onStart={setPicked} />
        <Panel title="Pruebas anteriores" flush><Result of={list}>{(rows) => <History rows={rows} selected={id} onSelect={setPicked} />}</Result></Panel>
      </div>
      <div className="min-w-0">
        {id === null ? (
          <Panel><Empty>Elige un mercado y lanza la primera prueba. La primera vez se descarga el histórico y después queda guardado.</Empty></Panel>
        ) : (
          <Result of={detail}>
            {(d) => (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-base font-semibold">
                    {d.symbol} en {d.timeframe}, {METHODS[d.method].label.toLowerCase()} <span className="font-normal text-soft">del {day(d.request.start)} al {day(d.request.end)}</span>
                  </h2>
                  {d.status === "done" && (
                    <div className="flex gap-2">
                      <a href={`/api/backtests/${d.id}/report`} download className={LINK}><FileText className="size-4" aria-hidden /> Informe</a>
                      <a href={`/api/backtests/${d.id}/trades.csv`} download className={LINK}><Download className="size-4" aria-hidden /> Operaciones CSV</a>
                    </div>
                  )}
                </div>
                {d.status === "running" && (
                  <Panel title={d.phase ?? "Preparando"} aside={<Button small busy={cancel.isPending} onClick={() => cancel.mutate(d.id)}>Cancelar</Button>}>
                    <div role="progressbar" aria-label="Avance de la prueba" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((d.progress ?? 0) * 100)} className="h-1.5 rounded-sm bg-raised">
                      <div className="h-full rounded-sm bg-info transition-[width]" style={{ width: `${(d.progress ?? 0) * 100}%` }} />
                    </div>
                    <p className="mt-3 text-sm text-soft">Puedes cambiar de pantalla: la prueba sigue en el servidor. Señales de DARTAN es la más lenta, porque reconstruye el análisis completo de cada vela.</p>
                  </Panel>
                )}
                {d.status === "failed" && <Notice kind="error">{d.error}</Notice>}
                {d.status === "cancelled" && <Notice>La prueba se canceló antes de terminar.</Notice>}
                {d.status === "done" && <BacktestResult key={d.id} d={d} catalog={catalog} />}
              </div>
            )}
          </Result>
        )}
      </div>
    </div>
  );
}

export default function BacktestingPage() {
  const catalog = useStrategies();
  return (
    <Page title="Probar con el pasado" intro="Comprueba qué habría pasado con una estrategia en el histórico, con costes y con tus límites de riesgo. Cada decisión usa solo velas ya cerradas y se ejecuta en la apertura siguiente.">
      <Result of={catalog}>{(c) => <Suspense fallback={<Loading />}><Workbench catalog={c} /></Suspense>}</Result>
    </Page>
  );
}
