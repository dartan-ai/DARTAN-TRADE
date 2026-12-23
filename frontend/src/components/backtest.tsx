"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { day, money, num, pct, price, shortDateTime, tone } from "@/lib/format";
import type { BacktestDetail, Params, StrategyInfo, StrategyResult, Verdict } from "@/lib/types";
import { cx, Empty, Loading, Notice, Panel, Stat } from "./ui";

const BacktestChart = dynamic(() => import("./chart").then((m) => m.BacktestChart), { ssr: false, loading: () => <Loading /> });

export const METHODS = {
  walk_forward: { label: "Walk-forward", hint: "Elige parámetros con el pasado y los prueba en el tramo siguiente, seis veces. Es la prueba más exigente." },
  oos: { label: "Fuera de muestra", hint: "Elige parámetros con el primer 70 % del periodo y los prueba en el 30 % restante." },
  fixed: { label: "Parámetros fijos", hint: "Usa tus parámetros en todo el periodo. Sirve para explorar, no para confirmar." },
} as const;

const REASONS: Record<string, string> = {
  stop_loss: "Stop-loss", trailing_stop: "Trailing stop", take_profit: "Take-profit", rule: "Regla de salida", end: "Fin del tramo",
};
const LEVEL: Record<Verdict["level"], string> = {
  insufficient: "text-caution", inconclusive: "text-soft", unconfirmed: "text-caution", negative: "text-down", favorable: "text-up",
};

export const VerdictTag = ({ level, title }: { level: Verdict["level"]; title: string }) => <span className={cx("font-medium", LEVEL[level])}>{title}</span>;

/** Media de R y su intervalo sobre una escala común. Si la barra toca el cero, no hay ventaja demostrada. */
function Interval({ v, wide }: { v: Verdict; wide?: boolean }) {
  if (v.low === null || v.high === null || v.mean_r === null) return <span className="text-faint">Sin intervalo</span>;
  const x = (r: number) => ((Math.max(-1.5, Math.min(1.5, r)) + 1.5) / 3) * 100;
  const color = v.high < 0 ? "bg-down" : v.low > 0 ? "bg-up" : "bg-faint";
  return (
    <div className={cx("flex items-center gap-3", wide ? "w-full" : "w-60")} title={`Media ${num(v.mean_r)} R, de ${num(v.low)} a ${num(v.high)} R`}>
      <div className="relative h-4 min-w-0 flex-1" aria-hidden>
        <span className="absolute inset-y-0 left-1/2 w-px bg-soft" />
        <span className={cx("absolute top-1.5 h-1 rounded-sm opacity-60", color)} style={{ left: `${x(v.low)}%`, width: `${Math.max(1, x(v.high) - x(v.low))}%` }} />
        <span className={cx("absolute top-1 size-2 -translate-x-1/2 rounded-full ring-2 ring-panel", color)} style={{ left: `${x(v.mean_r)}%` }} />
      </div>
      <span className="figures w-24 shrink-0 text-right text-xs text-soft">
        {num(v.low)} a {num(v.high)} R
      </span>
    </div>
  );
}

function Histogram({ bins }: { bins: StrategyResult["histogram"] }) {
  const top = Math.max(1, ...bins.map((b) => b.count));
  const first = bins[0], last = bins.at(-1);
  if (!first || !last) return <Empty>No hubo operaciones.</Empty>;
  const range = (b: (typeof bins)[number]) => (b === first ? `menos de ${num(b.to, 1)} R` : b === last ? `más de ${num(b.from, 1)} R` : `de ${num(b.from, 1)} a ${num(b.to, 1)} R`);
  return (
    <figure>
      <div className="flex h-36 items-end gap-0.5 border-b border-line" role="img" aria-label={bins.filter((b) => b.count).map((b) => `${range(b)}: ${b.count}`).join("; ")}>
        {bins.map((b) => (
          <div key={b.from} className="group relative flex h-full flex-1 items-end" title={`${range(b)}: ${b.count} operaciones`}>
            <div className={cx("w-full rounded-t-sm group-hover:brightness-125", b.to <= 0 ? "bg-down" : "bg-up")} style={{ height: `${(b.count / top) * 88}%` }} />
            {b.count === top && <span className="figures absolute inset-x-0 text-center text-2xs text-soft" style={{ bottom: "89%" }}>{b.count}</span>}
          </div>
        ))}
      </div>
      <div className="figures mt-1 flex text-2xs text-faint">
        {bins.map((b, i) => <span key={b.from} className="flex-1">{i % 4 === 0 ? `${num(b.from, 0)} R` : ""}</span>)}
      </div>
      <figcaption className="mt-2 text-xs text-faint">Operaciones según su resultado. 1 R es lo que se arriesgaba al entrar. Los extremos agrupan todo lo que queda fuera.</figcaption>
    </figure>
  );
}

/** Solo los parámetros que la prueba podía elegir. */
function paramText(params: Params, info?: StrategyInfo) {
  const free = Object.entries(params).filter(([k]) => info?.params.find((p) => p.key === k)?.grid.length);
  if (!free.length) return "Sin parámetros que elegir";
  return free
    .map(([k, v]) => `${info?.params.find((p) => p.key === k)?.label ?? k}: ${v.toLocaleString("es-ES")}`)
    .join(", ");
}

function Detail({ r, d, info }: { r: StrategyResult; d: BacktestDetail; info?: StrategyInfo }) {
  const m = r.metrics, h = r.benchmark, v = r.verdict;
  const compare: [string, string, string][] = [
    ["Rentabilidad total", pct(m.total_return, true), pct(h.total_return, true)],
    ["Rentabilidad anualizada", pct(m.annual_return, true), pct(h.annual_return, true)],
    ["Drawdown máximo", pct(m.max_drawdown), pct(h.max_drawdown)],
    ["Sharpe", num(m.sharpe), num(h.sharpe)],
    ["Sortino", num(m.sortino), num(h.sortino)],
  ];
  return (
    <div className="space-y-4">
      <Panel title={r.name} aside={`Prueba del ${day(r.from)} al ${day(r.to)}`}>
        <div className="grid items-center gap-x-8 gap-y-4 lg:grid-cols-[minmax(0,1fr)_minmax(16rem,24rem)]">
          <div>
            <p className={cx("text-lg font-semibold", LEVEL[v.level])}>{v.title}</p>
            <p className="mt-1 max-w-[70ch] text-sm text-soft">{v.text}</p>
          </div>
          <div>
            <p className="mb-1 text-xs text-faint">Ganancia media por operación, entre −1,5 y 1,5 R</p>
            <Interval v={v} wide />
            <p className="mt-1 text-xs text-faint">
              {v.trades} operaciones. Margen ajustado por {v.trials} {v.trials === 1 ? "prueba" : "pruebas"} en este mercado y temporalidad.
            </p>
          </div>
        </div>
      </Panel>
      <Panel title="Curva de capital" flush><BacktestChart curve={r.curve} initial={d.request.capital} /></Panel>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Frente a comprar y mantener" flush>
          <table className="grid-table">
            <thead><tr><th /><th className="num">Estrategia</th><th className="num">Comprar y mantener</th></tr></thead>
            <tbody>{compare.map(([k, a, b]) => <tr key={k}><td className="text-soft">{k}</td><td className="num font-medium">{a}</td><td className="num text-soft">{b}</td></tr>)}</tbody>
          </table>
        </Panel>
        <Panel title="Distribución de resultados"><Histogram bins={r.histogram} /></Panel>
      </div>
      <Panel title="Operaciones y costes">
        <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
          <Stat label="Tasa de acierto" value={pct(m.win_rate, false, 1)} sub={`${m.trades} operaciones`} />
          <Stat label="Profit factor" value={num(m.profit_factor)} sub={m.trades > 0 && m.profit_factor === null ? "Sin pérdidas con que comparar" : undefined} />
          <Stat label="Esperanza por operación" value={<span className={tone(m.expectancy)}>{money(m.expectancy, true)}</span>} sub={`${num(m.expectancy_r)} R`} />
          <Stat label="Ganancia y pérdida medias" value={`${money(m.avg_win)} / ${money(m.avg_loss)}`} />
          <Stat label="Antes de costes" value={<span className={tone(m.gross_pnl)}>{money(m.gross_pnl, true)}</span>} sub="Sin comisiones, spread ni deslizamiento" />
          <Stat label="Comisiones" value={money(m.fees)} />
          <Stat label="Spread y deslizamiento" value={money(m.slippage)} />
          <Stat label="Tiempo en mercado" value={pct(m.time_in_market, false, 1)} />
        </div>
      </Panel>
      {r.in_sample && (
        <Panel title="Al elegir y al probar" aside={`${r.variants} ${r.variants === 1 ? "variante" : "variantes"} por elección`} flush={r.folds.length > 0}>
          {r.folds.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="grid-table">
                <thead><tr><th>Tramo de prueba</th><th className="num">Sharpe al elegir</th><th className="num">Sharpe al probar</th><th className="num">Resultado</th><th className="num">Operaciones</th><th>Parámetros elegidos</th></tr></thead>
                <tbody>
                  {r.folds.map((f) => (
                    <tr key={f.from}>
                      <td>{day(f.from)} a {day(f.to)}</td><td className="num text-soft">{num(f.train_sharpe)}</td><td className="num">{num(f.sharpe)}</td>
                      <td className={cx("num", tone(f.return))}>{pct(f.return, true)}</td><td className="num">{f.trades}</td>
                      <td className="text-xs whitespace-normal! text-soft">{f.chosen || r.variants === 1 ? paramText(f.params, info) : "Ninguna variante llegó a 10 operaciones: se usaron tus parámetros"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-soft">
              Sharpe de {num(r.in_sample.sharpe)} en el periodo de elección y de {num(m.sharpe)} en el de prueba. Una caída grande indica sobreajuste. Parámetros elegidos: {paramText(r.params, info)}.
            </p>
          )}
        </Panel>
      )}
      <Panel title="Operaciones" aside={m.trades > r.trades.length && `Se muestran las ${r.trades.length} últimas de ${m.trades}. El CSV las incluye todas.`} flush>
        {r.trades.length === 0 ? <Empty>La estrategia no abrió ninguna operación en este periodo.</Empty> : (
          <div className="max-h-96 overflow-auto">
            <table className="grid-table">
              <thead className="sticky top-0 bg-panel"><tr><th>Entrada</th><th>Salida</th><th className="num">Precio de entrada</th><th className="num">Precio de salida</th><th className="num">Costes</th><th className="num">Resultado</th><th className="num">R</th><th>Motivo</th></tr></thead>
              <tbody>
                {[...r.trades].reverse().map((t) => (
                  <tr key={t.entry_time}>
                    <td className="text-soft">{shortDateTime(t.entry_time)}</td><td className="text-soft">{shortDateTime(t.exit_time)}</td>
                    <td className="num">{price(t.entry)}</td><td className="num">{price(t.exit)}</td><td className="num text-soft">{money(t.fees + t.slippage)}</td>
                    <td className={cx("num", tone(t.pnl))}>{money(t.pnl, true)}</td><td className="num">{num(t.r)}</td><td>{REASONS[t.reason] ?? t.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

export function BacktestResult({ d, catalog }: { d: BacktestDetail; catalog: StrategyInfo[] }) {
  const entries = Object.entries(d.result?.strategies ?? {});
  const [picked, setPicked] = useState<string | null>(null);
  if (!d.result || !entries.length) return null;
  const { data } = d.result;
  const key = picked && d.result.strategies[picked] ? picked : entries[0]![0];
  const c = d.request.costs;
  return (
    <div className="space-y-4">
      {data.simulated && <Notice kind="warning"><strong>Datos simulados.</strong> Este resultado no corresponde a ningún mercado real.</Notice>}
      {data.limited && <Notice kind="warning">El histórico disponible empieza el {day(data.from)}, después de la fecha que pediste.</Notice>}
      {entries.length > 1 && (
        <Panel title="Comparación" aside="Elige una fila para ver el detalle" flush>
          <div className="overflow-x-auto">
            <table className="grid-table">
              <thead><tr><th>Estrategia</th><th className="num">Resultado</th><th className="num">Sharpe</th><th className="num">Drawdown</th><th className="num">Operaciones</th><th>Ganancia media por operación (cero en el centro)</th><th>Conclusión</th></tr></thead>
              <tbody>
                {entries.map(([k, r]) => (
                  <tr key={k} className={cx("hover:bg-raised/60", k === key && "bg-raised")}>
                    <td className={cx(k === key && "shadow-[inset_2px_0_0_var(--color-info)]")}><button type="button" aria-pressed={k === key} className="font-semibold hover:text-info" onClick={() => setPicked(k)}>{r.name}</button></td>
                    <td className={cx("num", tone(r.metrics.total_return))}>{pct(r.metrics.total_return, true)}</td><td className="num">{num(r.metrics.sharpe)}</td><td className="num">{pct(r.metrics.max_drawdown)}</td>
                    <td className="num">{r.metrics.trades}</td><td><Interval v={r.verdict} /></td><td><VerdictTag {...r.verdict} /></td>
                  </tr>
                ))}
                <tr className="text-soft"><td>Comprar y mantener</td><td className="num">{pct(entries[0]![1].benchmark.total_return, true)}</td><td className="num">{num(entries[0]![1].benchmark.sharpe)}</td><td className="num">{pct(entries[0]![1].benchmark.max_drawdown)}</td><td /><td /><td>Referencia</td></tr>
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      <Detail key={key} r={d.result.strategies[key]!} d={d} info={catalog.find((s) => s.key === key)} />
      <p className="max-w-[90ch] text-xs text-faint">
        {data.simulated ? "Velas simuladas" : `${data.candles.toLocaleString("es-ES")} velas reales de ${data.market} en ${data.provider === "binance" ? "Binance (datos públicos)" : "Kraken"}`}, {data.missing} ausentes. Por ejecución: comisión {pct(c.fee_pct)}, deslizamiento {num(c.slippage_bps, 1)} pb y la mitad de un spread de {num(c.spread_bps, 1)} pb.
        El spread es un supuesto: el histórico no lo incluye. Riesgo por operación {pct(d.request.limits.risk_per_trade_pct)} y exposición máxima {pct(data.exposure_pct, false, 0)}, también para comprar y mantener. Sharpe y Sortino usan rendimientos diarios, sin tipo de interés.
        Los resultados históricos no garantizan resultados futuros.
      </p>
    </div>
  );
}
