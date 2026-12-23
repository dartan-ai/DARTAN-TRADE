"use client";

import { Download } from "lucide-react";
import dynamic from "next/dynamic";
import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { SymbolSelect } from "@/components/market";
import { cx, Empty, Loading, Page, Panel, Result, Stat } from "@/components/ui";
import { query, useAccount, useEquity, useStrategies, useTrades } from "@/lib/api";
import { fullDateTime, money, num, pct, price, providerName, qty, tone } from "@/lib/format";
import type { Group } from "@/lib/types";

const PERIODS = { by_day: "Día", by_week: "Semana", by_month: "Mes" } as const;
const REASONS: Record<string, string> = { manual: "Cierre manual", stop_loss: "Stop-loss", trailing_stop: "Trailing stop", take_profit: "Take-profit", emergency: "Parada de emergencia", strategy: "Regla de la estrategia", bot: "Decisión del bot", bot_stop: "Bot detenido a mano", bot_trim: "Pesaba demasiado" };
const EquityChart = dynamic(() => import("@/components/chart").then((m) => m.EquityChart), { ssr: false, loading: () => <Loading /> });

function Breakdown({ rows, label }: { rows: Group[]; label: string }) {
  return (
    <table className="grid-table">
      <thead><tr><th>{label}</th><th className="num">Operaciones</th><th className="num">Acierto</th><th className="num">Resultado</th></tr></thead>
      <tbody>{rows.map((g) => <tr key={g.key}><td>{REASONS[g.key] ?? g.key}</td><td className="num">{g.trades}</td><td className="num">{pct(g.win_rate, false, 0)}</td><td className={cx("num", tone(g.pnl))}>{money(g.pnl, true)}</td></tr>)}</tbody>
    </table>
  );
}

export default function HistoryPage() {
  const [symbol, setSymbol] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [period, setPeriod] = useState<keyof typeof PERIODS>("by_day");
  const [strategy, setStrategy] = useState("");
  const filters = { symbol, strategy, start, end };
  const strategies = useStrategies();
  const equity = useEquity();
  const account = useAccount();
  const trades = useTrades(filters);
  return (
    <Page
      title="Historial"
      intro="Operaciones cerradas de la cuenta simulada actual. Los resultados son netos de comisiones y las fechas de los filtros, UTC."
      actions={
        <>
          <div className="w-48"><SymbolSelect value={symbol} onChange={setSymbol} optional="Todos los activos" /></div>
          <select aria-label="Quién la hizo" className="field w-auto!" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
            <option value="">Hechas por cualquiera</option><option value="manual">Hechas por mí</option><option value="bot">Hechas por el bot</option>
            {(strategies.data ?? []).map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
          </select>
          <input type="date" aria-label="Desde" className="field w-auto!" value={start} max={end || undefined} onChange={(e) => setStart(e.target.value)} />
          <input type="date" aria-label="Hasta" className="field w-auto!" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} />
          {!!trades.data?.total && <a href={`/api/paper/trades.csv${query(filters)}`} download className="inline-flex h-10 items-center gap-1.5 rounded-sm border pointer-coarse:h-12 border-line px-3.5 text-sm font-medium hover:bg-raised"><Download className="size-4" aria-hidden /> Exportar CSV</a>}
        </>
      }
    >
      <Result of={trades}>
        {({ stats: s, trades: rows, total }) =>
          total === 0 ? (
            <Panel><Empty>{symbol || strategy || start || end ? "Ninguna operación coincide con los filtros." : "Todavía no hay operaciones cerradas. Aparecerán aquí al cerrar una posición en Practicar."}</Empty></Panel>
          ) : (
            <>
              <Panel>
                <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4 xl:grid-cols-8">
                  <Stat label="Resultado neto" value={<span className={tone(s.net_pnl)}>{money(s.net_pnl, true)}</span>} sub={`${s.trades} ${s.trades === 1 ? "operación" : "operaciones"}`} />
                  <Stat label="Tasa de acierto" value={pct(s.win_rate, false, 1)} sub={`${s.wins} ganadas, ${s.losses} perdidas`} />
                  <Stat label="Profit factor" value={num(s.profit_factor)} sub={s.profit_factor === null ? "Sin pérdidas con que comparar" : undefined} />
                  <Stat label="Esperanza por operación" value={money(s.expectancy, true)} />
                  <Stat label="Ganancia media" value={money(s.avg_win)} />
                  <Stat label="Pérdida media" value={money(s.avg_loss)} />
                  <Stat label="Comisiones" value={money(s.fees)} sub={`Spread y deslizamiento ${money(s.execution_cost)}`} />
                  <Stat label="Drawdown máximo" value={pct(s.max_drawdown)} sub="De toda la cuenta" />
                </div>
                {s.trades < 30 && <p className="mt-4 text-xs text-faint">Con {s.trades} {s.trades === 1 ? "operación" : "operaciones"} estas cifras no dicen nada fiable sobre una estrategia.</p>}
              </Panel>
              {account.data && (equity.data?.length ?? 0) > 1 && <Panel title="Evolución de tu dinero" aside="Toda la cuenta, sin filtros" flush><EquityChart points={equity.data!} initial={account.data.initial_capital} /></Panel>}
              <div className="grid items-start gap-4 lg:grid-cols-2 2xl:grid-cols-4">
                <Panel title="Por periodo" flush aside={<select aria-label="Periodo" className="field h-7! w-auto! text-xs!" value={period} onChange={(e) => setPeriod(e.target.value as keyof typeof PERIODS)}>{Object.entries(PERIODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}><Breakdown rows={[...s[period]].reverse().slice(0, 31)} label={PERIODS[period]} /></Panel>
                <Panel title="Por activo" flush><Breakdown rows={s.by_symbol} label="Activo" /></Panel>
                <Panel title="Por estrategia" flush><Breakdown rows={s.by_strategy} label="Origen" /></Panel>
                <Panel title="Por motivo de salida" flush><Breakdown rows={s.by_reason} label="Motivo" /></Panel>
              </div>
              <Panel title="Operaciones" aside={total > rows.length && `Se muestran las ${rows.length} últimas de ${total}. El CSV las incluye todas.`} flush>
                <div className="overflow-x-auto">
                  <table className="grid-table">
                    <thead><tr><th>Cerrada</th><th>Activo</th><th className="num">Cantidad</th><th className="num">Entrada</th><th className="num">Salida</th><th className="num">Comisiones</th><th className="num">Resultado</th><th className="num">R</th><th>Motivo</th><th>Origen</th><th>Datos</th></tr></thead>
                    <tbody>
                      {rows.map((t) => (
                        <tr key={t.id}>
                          <td className="text-soft">{t.closed_at && fullDateTime(t.closed_at)}</td><td><AssetName symbol={t.symbol} /></td><td className="num">{qty(t.qty)}</td>
                          <td className="num">{price(t.entry_price)}</td><td className="num">{price(t.exit_price)}</td><td className="num text-soft">{money(t.entry_fee + (t.exit_fee ?? 0))}</td>
                          <td className={cx("num", tone(t.pnl))}>{money(t.pnl, true)}</td><td className="num">{num(t.r_multiple)}</td><td>{t.exit_label}</td><td className="text-soft">{t.strategy ?? "Manual"}</td><td className="text-xs text-faint">{t.simulated_data ? "simulados" : providerName(t.provider)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </>
          )
        }
      </Result>
    </Page>
  );
}
