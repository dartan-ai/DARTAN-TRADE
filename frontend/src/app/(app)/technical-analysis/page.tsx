"use client";

import { SymbolSelect } from "@/components/market";
import { EvidenceScale, HigherTable, PlanTable, PointsTo } from "@/components/reading";
import { cx, Empty, Notice, Page, Panel, Result, TimeframePicker, TrendTag } from "@/components/ui";
import { useAnalysis } from "@/lib/api";
import { compact, fullDateTime, num, pct, price, providerName } from "@/lib/format";
import { useSelection } from "@/lib/selection";
import type { Bias, Level } from "@/lib/types";

const BIAS = { bullish: "up", bearish: "down", neutral: "range" } as const;
const BIAS_TEXT = { bullish: "Alcista", bearish: "Bajista", neutral: "Neutral" };
const Bias = ({ b }: { b: Bias }) => <TrendTag direction={BIAS[b]}>{BIAS_TEXT[b]}</TrendTag>;

const VALUES: [string, string, (v: number | null | undefined) => string][] = [
  ["rsi", "RSI (14)", (v) => num(v, 1)], ["macd", "MACD (12, 26)", price], ["macd_signal", "Señal MACD (9)", price], ["macd_hist", "Histograma MACD", price],
  ["ema9", "EMA 9", price], ["ema21", "EMA 21", price], ["ema50", "EMA 50", price], ["ema200", "EMA 200", price], ["sma20", "SMA 20", price],
  ["bb_upper", "Bollinger superior", price], ["bb_lower", "Bollinger inferior", price], ["vwap", "VWAP", price],
  ["atr", "ATR (14)", price], ["atr_pct", "ATR sobre precio", (v) => pct(v)], ["adx", "ADX (14)", (v) => num(v, 1)],
  ["volume_ratio", "Volumen / media 20", (v) => (v == null ? "–" : `${num(v, 2)}×`)], ["obv", "OBV", compact],
];

function Levels({ title, rows, close }: { title: string; rows: Level[]; close: number }) {
  return (
    <div>
      <h3 className="mb-1.5 text-xs text-faint">{title}</h3>
      {rows.length ? (
        <ul className="figures space-y-1 text-sm">
          {rows.map((l) => (
            <li key={l.price} className="flex justify-between gap-3">
              <span className="font-semibold">{price(l.price)}</span>
              <span className="text-soft">{pct((l.price / close - 1) * 100, true)}</span>
              <span className="text-faint">{l.touches} {l.touches === 1 ? "toque" : "toques"}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-soft">Ninguno en las últimas 300 velas.</p>
      )}
    </div>
  );
}

export default function AnalysisPage() {
  const { symbol, setSymbol, timeframe, setTimeframe } = useSelection();
  const a = useAnalysis(symbol, timeframe);
  return (
    <Page
      title="Technical Analysis"
      intro="El análisis usa solo velas cerradas y cambia cuando cierra la siguiente."
      actions={<><div className="w-36"><SymbolSelect value={symbol} onChange={setSymbol} /></div><TimeframePicker value={timeframe} onChange={setTimeframe} /></>}
    >
      <Result of={a}>
        {(d) => {
          const { state: s, evaluation: ev } = d;
          if (!s || !ev) return <Empty>{d.reason}</Empty>;
          return (
            <div className="grid items-start gap-4 lg:grid-cols-2 2xl:grid-cols-3">
              {!d.quality.usable && <div className="lg:col-span-2 2xl:col-span-3"><Notice kind="warning">Las velas están incompletas o atrasadas. Estos valores no generan señales.</Notice></div>}
              <div className="min-w-0 space-y-4">
              <Panel title={<TrendTag direction={s.direction}>{s.label}</TrendTag>} aside={`Fase: ${s.phase.toLowerCase()}`}>
                <ul className="space-y-2 text-sm">
                  {s.criteria.map((c) => (
                    <li key={c.name} className="grid grid-cols-[1fr_auto] gap-x-3">
                      <span>{c.name}</span>
                      <Bias b={c.bias} />
                      <span className="col-span-2 text-xs text-faint">{c.detail}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-4 border-t border-line pt-3 text-xs text-faint">
                  Vela de las {fullDateTime(s.candle_time)}. {d.simulated ? "Datos simulados." : `Datos de ${providerName(d.provider)}, ${d.market}.`}
                </p>
              </Panel>
              <Panel title="Indicadores">
                <dl className="figures grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm">
                  {VALUES.map(([k, label, f]) => (
                    <div key={k} className="flex justify-between gap-2"><dt className="text-faint">{label}</dt><dd className="font-medium">{f(s.indicators[k])}</dd></div>
                  ))}
                </dl>
              </Panel>
              </div>
              <div className="min-w-0 space-y-4">
              <Panel title="Cuánto coinciden las pistas (confluencia)">
                <EvidenceScale evidence={ev.evidence} score={ev.score} side={ev.side} />
                <div className="mt-4 space-y-3 border-t border-line pt-4 text-sm">
                  {ev.direction ? (
                    <>
                      <p className="font-semibold"><PointsTo side={ev.direction} /></p>
                      <p className="text-soft">{ev.summary}</p>
                      {ev.plan && <PlanTable plan={ev.plan} symbol={d.symbol} side={ev.direction} />}
                    </>
                  ) : (
                    <>
                      <p className="font-semibold">Por qué no hay señal</p>
                      <ul className="list-disc space-y-1 pl-4 text-soft">{ev.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
                    </>
                  )}
                </div>
              </Panel>
              <Panel title="Qué hace el precio a más largo plazo"><HigherTable rows={ev.higher} /></Panel>
              </div>
              <div className="min-w-0 space-y-4">
              <Panel title="Condiciones detectadas">
                {s.conditions.length ? (
                  <ul className="space-y-3 text-sm">
                    {s.conditions.map((c) => (
                      <li key={c.code}>
                        <div className="flex justify-between gap-3"><span className="font-medium">{c.label}</span><Bias b={c.bias} /></div>
                        <p className="text-xs text-soft">{c.detail}</p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-soft">Nada destacable en la última vela cerrada.</p>
                )}
              </Panel>
              <Panel title="Niveles">
                <div className="grid gap-5 sm:grid-cols-2">
                  <Levels title="Resistencias" rows={s.resistances} close={s.close} />
                  <Levels title="Soportes" rows={s.supports} close={s.close} />
                </div>
                {s.fibonacci && (
                  <div className="mt-5 border-t border-line pt-3">
                    <h3 className="mb-1.5 text-xs text-faint">Fibonacci del último tramo {s.fibonacci.direction === "up" ? "alcista" : "bajista"}</h3>
                    <ul className={cx("figures grid grid-cols-2 gap-x-6 gap-y-1 text-sm")}>
                      {s.fibonacci.levels.map((l) => <li key={l.ratio} className="flex justify-between"><span className="text-faint">{num(l.ratio * 100, 1)} %</span><span>{price(l.price)}</span></li>)}
                    </ul>
                  </div>
                )}
              </Panel>
              </div>
            </div>
          );
        }}
      </Result>
    </Page>
  );
}
