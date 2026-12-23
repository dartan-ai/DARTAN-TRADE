"use client";

import { useState } from "react";
import { ago, day, fullDateTime, num, pct, price, providerName, shortDateTime, tone } from "@/lib/format";
import type { Compared, InsightDetail, InsightResult, Regime } from "@/lib/types";
import { cx, Notice, Panel, Stat, TrendTag } from "./ui";

const COMPARED: Record<Compared, { text: string; cls: string }> = {
  better: { text: "Mejora la referencia", cls: "text-up" },
  worse: { text: "Peor que la referencia", cls: "text-down" },
  inconclusive: { text: "Sin mejora clara", cls: "text-soft" },
  insufficient: { text: "Datos insuficientes", cls: "text-caution" },
};
const Say = ({ r, id }: { r: InsightResult; id: string }) => <p className="max-w-[75ch] text-sm text-soft">{r.report.find((s) => s.key === id)?.text}</p>;

/** Rango previsto sobre una escala que lo deja centrado. */
function RangeScale({ v }: { v: Extract<InsightResult["volatility"], { available: true }>["range"] }) {
  const pad = (v.high - v.low) * 0.25;
  const x = (p: number) => ((p - v.low + pad) / (v.high - v.low + 2 * pad)) * 100;
  return (
    <div className="figures pb-10 pt-6" role="img" aria-label={`Entre ${price(v.low)} y ${price(v.high)}, con el precio en ${price(v.price)}`}>
      <div className="relative h-2 rounded-sm bg-raised">
        <span className="absolute inset-y-0 rounded-sm bg-info-deep" style={{ left: `${x(v.low)}%`, width: `${x(v.high) - x(v.low)}%` }} />
        <span className="absolute -inset-y-1.5 w-0.5 -translate-x-1/2 bg-ink" style={{ left: `${x(v.price)}%` }} />
        <span className="absolute bottom-5 -translate-x-1/2 whitespace-nowrap text-xs text-soft" style={{ left: `${x(v.price)}%` }}>Cierre {price(v.price)}</span>
        {[v.low, v.high].map((p) => (
          <span key={p} className="absolute top-4 -translate-x-1/2 whitespace-nowrap text-sm font-semibold" style={{ left: `${x(p)}%` }}>
            {price(p)} <span className={cx("text-xs font-normal", tone(p - v.price))}>{pct((p / v.price - 1) * 100, true, 1)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

const SIDE = { up: "var(--color-up)", down: "var(--color-down)", range: "var(--color-info)" };
const shade = (g: Regime) => ({ background: SIDE[g.side], opacity: 0.16 + 0.16 * g.volatility });

/** Precio con el régimen de cada vela como fondo. */
function Timeline({ r }: { r: Extract<InsightResult["regimes"], { available: true }> }) {
  const [at, setAt] = useState<number | null>(null);
  const t = r.timeline, n = t.length;
  const closes = t.map((p) => p[1]);
  const lo = Math.min(...closes), hi = Math.max(...closes), H = 160;
  const y = (v: number) => H - 8 - ((v - lo) / (hi - lo || 1)) * (H - 16);
  const runs: { from: number; to: number; id: number }[] = [];
  t.forEach((p, i) => {
    const last = runs.at(-1);
    if (last?.id === p[2]) last.to = i + 1;
    else runs.push({ from: i, to: i + 1, id: p[2] });
  });
  const by = new Map(r.groups.map((g) => [g.id, g]));
  const shown = t[at ?? n - 1]!;
  return (
    <figure>
      <figcaption className="figures mb-2 text-xs text-soft">
        {shortDateTime(shown[0])}: <strong className="text-ink">{price(shown[1])}</strong>, {by.get(shown[2])?.name.toLowerCase()}
      </figcaption>
      <svg
        viewBox={`0 0 ${n} ${H}`} preserveAspectRatio="none" className="h-40 w-full" role="img" aria-label={`Precio y régimen de las últimas ${n} velas`}
        onPointerMove={(e) => { const b = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(n - 1, Math.floor(((e.clientX - b.left) / b.width) * n)))); }}
        onPointerLeave={() => setAt(null)}
      >
        {runs.map((s) => { const g = by.get(s.id)!; return <rect key={s.from} x={s.from} width={s.to - s.from} y={0} height={H} fill={SIDE[g.side]} opacity={shade(g).opacity} />; })}
        <polyline points={t.map((p, i) => `${i + 0.5},${y(p[1])}`).join(" ")} fill="none" stroke="var(--color-ink)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        {at !== null && <line x1={at + 0.5} x2={at + 0.5} y1={0} y2={H} stroke="var(--color-soft)" vectorEffect="non-scaling-stroke" />}
      </svg>
    </figure>
  );
}

const Reason = ({ children }: { children: string }) => <p className="text-sm text-soft">{children}</p>;

export function Insight({ d }: { d: InsightDetail }) {
  const r = d.result;
  if (!r) return null;
  const { volatility: v, direction: dir, regimes: reg, anomalies: an, signals: sig, patterns: pat, statistics: st, data } = r;
  const expired = Date.now() / 1000 > r.valid_until;
  const stats: [string, string, string?][] = [
    ["Volatilidad anualizada", pct(st.annual_volatility, false, 0)],
    [`Pérdida en ${r.span}, 5 % peor`, pct(-st.var_95, false, 1), `De media, ${pct(-st.shortfall_95, false, 1)} en esos casos`],
    ["Mayor caída desde máximos", pct(-st.max_drawdown, false, 0)],
    [`Mejor y peor en ${r.span}`, `${pct(st.best, true, 0)} / ${pct(st.worst, true, 0)}`],
    ["Exceso de curtosis", num(st.excess_kurtosis, 1), "Por encima de 0: más extremos que una normal"],
    ["Memoria del rendimiento", num(st.autocorrelation, 3), "Cerca de 0: una vela no anticipa la siguiente"],
    ["Memoria de la volatilidad", num(st.volatility_memory, 2), "Por encima de 0: los días agitados se agrupan"],
    ["Asimetría", num(st.skew, 2)],
  ];
  return (
    <div className="space-y-4">
      {data.simulated && <Notice kind="warning"><strong>Datos simulados.</strong> Este análisis no corresponde a ningún mercado real.</Notice>}
      {expired && <Notice kind="warning">Este análisis caducó el {fullDateTime(r.valid_until)}. Vuelve a lanzarlo para tener conclusiones actuales.</Notice>}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Cuánto puede moverse" aside={`Próximas ${r.span}`}>
          {v.available ? (
            <>
              <RangeScale v={v.range} />
              <Say r={r} id="volatility" />
              <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 sm:grid-cols-3">
                <Stat label="Volatilidad prevista" value={pct(v.expected_pct, false, 1)} sub={`Mayor que en el ${pct(v.percentile, false, 0)} del histórico`} />
                <Stat label="Volatilidad reciente" value={pct(v.current_pct, false, 1)} />
                <Stat label="Error frente a la referencia" value={<span className={v.publish ? "text-up" : undefined}>{pct(-v.relative, true, 1)}</span>} sub={v.reference} />
              </div>
            </>
          ) : <Reason>{v.reason}</Reason>}
        </Panel>
        <Panel title="Hacia dónde" aside={dir.available && `${dir.tested.toLocaleString("es-ES")} velas de prueba`}>
          {dir.available ? (
            <>
              <p className="mb-2 text-lg font-semibold">{dir.prediction ? `${pct(dir.prediction.probability_up, false, 0)} de probabilidad de subida` : dir.publish ? "Sin predicción para esta vela" : "Sin predicción: no hay ventaja medible"}</p>
              <Say r={r} id="direction" />
              <div className="-mx-4 mt-4 overflow-x-auto border-t border-line">
                <table className="grid-table">
                  <thead><tr><th>Modelo</th><th className="num">Error (log loss)</th><th className="num">AUC</th><th>Resultado</th></tr></thead>
                  <tbody>
                    <tr className="text-soft"><td>Frecuencia histórica</td><td className="num">{num(dir.reference.log_loss, 4)}</td><td className="num">{num(0.5, 3)}</td><td>Referencia</td></tr>
                    {dir.models.map((m) => <tr key={m.key}><td>{m.name}</td><td className="num">{num(m.log_loss, 4)}</td><td className="num">{num(m.auc, 3)}</td><td className={COMPARED[m.level].cls}>{COMPARED[m.level].text}</td></tr>)}
                  </tbody>
                </table>
              </div>
              {dir.missing.length > 0 && <p className="mt-2 text-xs text-caution">{dir.missing.join(", ")} no se ha podido cargar en este equipo. En Windows suele faltar Visual C++ Redistributable.</p>}
              <details className="mt-3 border-t border-line pt-3 text-sm">
                <summary className="text-soft hover:text-ink">Fiabilidad y variables de {dir.models.find((m) => m.key === dir.best)?.name}</summary>
                <div className="mt-3 grid gap-5 sm:grid-cols-2">
                  <div>
                    <h3 className="mb-1.5 text-xs text-faint">Probabilidad dada y subidas reales</h3>
                    <ul className="figures space-y-1">{dir.calibration.map((c) => <li key={c.from} className="flex justify-between gap-3"><span className="text-soft">{pct(c.predicted, false, 0)}</span><span className="font-medium">{pct(c.observed, false, 0)}</span><span className="text-faint">{c.count.toLocaleString("es-ES")} velas</span></li>)}</ul>
                  </div>
                  <div>
                    <h3 className="mb-1.5 text-xs text-faint">Lo que más usa</h3>
                    {dir.importance.some((i) => i.loss > 0) ? <ol className="list-decimal space-y-1 pl-4 text-soft">{dir.importance.filter((i) => i.loss > 0).map((i) => <li key={i.name}>{i.name}</li>)}</ol> : <p className="text-soft">Ninguna variable le ayuda a acertar.</p>}
                  </div>
                </div>
              </details>
            </>
          ) : <Reason>{dir.reason}</Reason>}
        </Panel>
      </div>
      <Panel title="Régimen de mercado" aside={reg.available && `Probabilidad del régimen actual: ${pct(reg.current.probability, false, 0)}`}>
        {reg.available ? (
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_30rem]">
            <div className="min-w-0"><Timeline r={reg} /><div className="mt-3"><Say r={r} id="regimes" /></div></div>
            <div className="overflow-x-auto">
              <table className="grid-table">
                <thead><tr><th>Régimen</th><th className="num">Tiempo</th><th className="num">Duración típica</th><th className="num">Movimiento posterior</th></tr></thead>
                <tbody>
                  {reg.groups.map((g) => (
                    <tr key={g.id} className={cx(g.id === reg.current.id && "bg-raised font-medium")}>
                      <td><span className="mr-2 inline-block size-3 rounded-sm align-[-1px]" style={shade(g)} aria-hidden />{g.name}</td>
                      <td className="num">{pct(g.share, false, 0)}</td><td className="num">{g.duration === null ? "–" : `${num(g.duration, 0)} velas`}</td><td className="num">{pct(g.move)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : <Reason>{reg.reason}</Reason>}
      </Panel>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Calidad de las señales" aside={`Con comisión del ${pct(r.fee_pct)} por lado`}>
          {sig.available ? (
            <>
              <Say r={r} id="signals" />
              {sig.scores.map((s) => <p key={s.strategy} className="mt-3 text-sm"><strong className="font-semibold">{s.strategy}</strong> da señal ahora: {pct(s.probability, false, 0)} de probabilidad de acabar en ganancia.</p>)}
              {!sig.publish && sig.live.length > 0 && <p className="mt-3 text-sm">Dan señal ahora, sin puntuar: {sig.live.join(", ")}.</p>}
              <div className="-mx-4 mt-4 overflow-x-auto border-t border-line">
                <table className="grid-table">
                  <thead><tr><th>Estrategia</th><th className="num">Operaciones</th><th className="num">Acierto</th><th className="num">Media (R)</th></tr></thead>
                  <tbody>{sig.by_strategy.map((s) => <tr key={s.name}><td>{s.name}</td><td className="num">{s.trades}</td><td className="num">{pct(s.win_rate, false, 0)}</td><td className={cx("num", tone(s.mean_r))}>{num(s.mean_r)}</td></tr>)}</tbody>
                </table>
              </div>
            </>
          ) : <Reason>{sig.reason}</Reason>}
        </Panel>
        <Panel title="Anomalías">
          {an.available ? (
            <>
              <Say r={r} id="anomalies" />
              <div className="-mx-4 mt-4 max-h-80 overflow-auto border-t border-line">
                <table className="grid-table">
                  <thead className="sticky top-0 bg-panel"><tr><th>Vela</th><th className="num">Variación</th><th>Fuera de lo normal</th></tr></thead>
                  <tbody>{an.latest.map((a) => <tr key={a.time}><td className="text-soft">{shortDateTime(a.time)}</td><td className={cx("num", tone(a.change_pct))}>{pct(a.change_pct, true)}</td><td className="whitespace-normal!">{a.causes.map((c) => `${c.name.toLowerCase()} (${num(c.z, 0)})`).join(", ")}</td></tr>)}</tbody>
                </table>
              </div>
              <p className="mt-3 text-xs text-faint">Entre paréntesis, desviaciones respecto a las 200 velas anteriores.</p>
            </>
          ) : <Reason>{an.reason}</Reason>}
        </Panel>
      </div>
      <Panel title="Patrones de velas" flush>
        <div className="p-4"><Say r={r} id="patterns" /></div>
        <div className="overflow-x-auto border-t border-line">
          <table className="grid-table">
            <thead><tr><th>Patrón</th><th>Se le atribuye</th><th className="num">Casos</th><th className="num">Media tras {r.span}</th><th className="num">Diferencia con lo habitual</th><th className="num">Subió</th><th>Efecto medido</th><th className="num">Último</th></tr></thead>
            <tbody>
              {pat.rows.map((p) => (
                <tr key={p.key}>
                  <td className="font-medium">{p.name}</td><td><TrendTag direction={p.bias === "bullish" ? "up" : p.bias === "bearish" ? "down" : "range"}>{p.bias === "bullish" ? "Subida" : p.bias === "bearish" ? "Bajada" : "Indecisión"}</TrendTag></td>
                  <td className="num">{p.count}</td><td className="num">{pct(p.mean, true)}</td><td className="num text-soft">{p.low === null ? "–" : `${num(p.low, 1)} a ${num(p.high, 1)} puntos`}</td><td className="num">{pct(p.up_share, false, 0)}</td>
                  <td className={p.level === "higher" ? "text-up" : p.level === "lower" ? "text-down" : "text-soft"}>{{ higher: "Por encima de lo habitual", lower: "Por debajo de lo habitual", none: "Ninguno", insufficient: "Pocos casos" }[p.level]}</td>
                  <td className="num text-soft">{p.ago === null ? "–" : p.ago === 0 ? "Esta vela" : `Hace ${p.ago} velas`}</td>
                </tr>
              ))}
              <tr className="text-soft"><td>Cualquier vela</td><td /><td /><td className="num">{pct(pat.usual, true)}</td><td /><td className="num">{pct(pat.usual_up, false, 0)}</td><td>Referencia</td><td /></tr>
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Estadística del periodo">
        <div className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-4">{stats.map(([label, value, sub]) => <Stat key={label} label={label} value={value} sub={sub} />)}</div>
      </Panel>
      <Panel title="Método y límites">
        <ul className="max-w-[90ch] list-disc space-y-1.5 pl-4 text-sm text-soft">{r.limits.map((l) => <li key={l}>{l}</li>)}</ul>
        <p className="mt-3 text-xs text-faint">
          {data.candles.toLocaleString("es-ES")} velas {data.simulated ? "simuladas" : `reales de ${data.market} en ${providerName(data.provider)}`}, del {day(data.from)} al {day(data.to)}, {data.missing} ausentes. Analizado {ago(d.finished_at ?? d.created_at)}.
        </p>
      </Panel>
    </div>
  );
}
