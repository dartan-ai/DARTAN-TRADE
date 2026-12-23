"use client";

import { LayoutPanelLeft } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AccountStats, Positions } from "@/components/account";
import { ChartPanel } from "@/components/chart-panel";
import { Watchlist } from "@/components/market";
import { EvidenceScale } from "@/components/reading";
import { cx, Empty, Notice, Panel, Result, SideTag, Stat, TrendTag } from "@/components/ui";
import { useAccount, useAnalysis, useEvents, useNews, useOverview, useSignals, useTrades } from "@/lib/api";
import { ago, BASIS, base, compact, dateTime, money, pct, providerName, tone } from "@/lib/format";
import { usePref } from "@/lib/prefs";
import { useSelection } from "@/lib/selection";
import type { Overview, Quote } from "@/lib/types";

const PANELS = { market: "Resumen de mercado", watchlist: "Lista de seguimiento", reading: "Lectura del activo", movers: "Subidas y bajadas", account: "Cartera simulada", activity: "Actividad" } as const;
type PanelId = keyof typeof PANELS;
const ALL = Object.keys(PANELS) as PanelId[];

function MarketStrip() {
  const o = useOverview();
  return (
    <Panel flush>
      <Result of={o}>
        {(d) => (
          <div className="grid grid-cols-2 gap-x-6 gap-y-4 px-4 py-3 md:grid-cols-4">
            {d.global.available ? (
              <>
                <Stat label="Capitalización total" value={`${compact(d.global.market_cap_usd)} USD`} sub={<span className={tone(d.global.market_cap_change_24h)}>{pct(d.global.market_cap_change_24h, true)} en 24 h</span>} />
                <Stat label="Volumen global, 24 h" value={`${compact(d.global.volume_usd)} USD`} sub={d.global.source} />
                <Stat label="Dominancia de Bitcoin" value={pct(d.global.btc_dominance, false, 1)} sub={d.global.source} />
              </>
            ) : (
              <div className="col-span-2 md:col-span-3">
                <div className="text-xs text-faint">Capitalización, volumen global y dominancia</div>
                <p className="mt-1 text-sm text-soft">Sin datos. {d.global.reason}.</p>
              </div>
            )}
            <Stat label={`Volumen en ${providerName(d.provider)}, 24 h`} value={compact(d.provider_volume)} sub={`${d.markets} mercados con volumen`} />
          </div>
        )}
      </Result>
    </Panel>
  );
}

function MoverList({ title, rows, onSelect, volume }: { title: string; rows: Quote[]; onSelect: (s: string) => void; volume?: boolean }) {
  return (
    <div className="min-w-0">
      <h3 className="px-4 pb-1 pt-3 text-xs text-faint">{title}</h3>
      {rows.length === 0 && <p className="px-4 pb-3 text-sm text-soft">Ninguno ahora mismo.</p>}
      <ul className="figures pb-2 text-sm">
        {rows.slice(0, 5).map((q) => (
          <li key={q.symbol}>
            <button type="button" onClick={() => onSelect(q.symbol)} className="flex w-full items-center justify-between gap-2 px-4 py-1 hover:bg-raised">
              <span className="font-semibold">{base(q.symbol)}</span>
              {volume ? <span className="whitespace-nowrap text-soft">{compact(q.quote_volume)}</span> : <span className={cx("whitespace-nowrap", tone(q.change_pct))}>{pct(q.change_pct, true)}</span>}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Movers({ onSelect }: { onSelect: (s: string) => void }) {
  const o = useOverview();
  return (
    <Panel title="Subidas, bajadas y más negociados" flush aside={o.data && `Variación ${BASIS[o.data.change_basis]}`}>
      <Result of={o}>
        {(d: Overview) => (
          <>
            <div className="grid sm:grid-cols-3">
              <MoverList title="Mayores subidas" rows={d.gainers} onSelect={onSelect} />
              <MoverList title="Mayores bajadas" rows={d.losers} onSelect={onSelect} />
              <MoverList title="Más negociados" rows={d.most_traded} onSelect={onSelect} volume />
            </div>
            <p className="border-t border-line px-4 py-2 text-xs text-faint">Subidas y bajadas: solo mercados con más de {compact(d.min_volume)} de volumen, sin monedas estables.</p>
          </>
        )}
      </Result>
    </Panel>
  );
}

function Reading({ symbol, timeframe }: { symbol: string; timeframe: Parameters<typeof useAnalysis>[1] }) {
  const a = useAnalysis(symbol, timeframe);
  return (
    <Panel title={`Lectura de ${base(symbol)} en ${timeframe}`} aside={<Link href="/technical-analysis" className="text-info hover:underline">Ver análisis</Link>}>
      <Result of={a}>
        {(d) =>
          d.state && d.evaluation ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2 text-sm font-semibold">
                <TrendTag direction={d.state.direction}>{d.state.label}</TrendTag>
                <span className="text-xs font-normal text-faint">{d.state.phase}</span>
              </div>
              <EvidenceScale evidence={d.evaluation.evidence} score={d.evaluation.score} side={d.evaluation.side} />
              <div className="border-t border-line pt-3 text-sm">
                <p className="font-medium">{d.evaluation.direction ? <SideTag side={d.evaluation.direction} /> : "Sin señal"}</p>
                <p className="mt-1 text-xs text-soft">{d.evaluation.direction ? d.evaluation.summary : d.evaluation.blockers[0]}</p>
              </div>
            </div>
          ) : (
            <Notice>{d.reason}</Notice>
          )
        }
      </Result>
    </Panel>
  );
}

const TABS = { signals: "Señales", trades: "Operaciones", alerts: "Alertas", news: "Noticias" } as const;

function ActivityPanel() {
  const [tab, setTab] = useState<keyof typeof TABS>("signals");
  const signals = useSignals({ limit: 8 });
  const trades = useTrades();
  const events = useEvents();
  const news = useNews({ hours: 24, events: "true", limit: 8 });
  const item = "flex items-baseline justify-between gap-3 border-b border-line/60 px-4 py-2 text-sm last:border-b-0";
  return (
    <Panel
      flush title="Actividad"
      aside={
        <div role="group" aria-label="Tipo de actividad" className="flex gap-1">
          {(Object.keys(TABS) as (keyof typeof TABS)[]).map((t) => (
            <button key={t} type="button" aria-pressed={t === tab} onClick={() => setTab(t)} className={cx("rounded-sm px-2 py-1", t === tab ? "bg-raised font-semibold text-ink" : "hover:text-ink")}>
              {TABS[t]}
            </button>
          ))}
        </div>
      }
    >
      {tab === "signals" && (
        <Result of={signals}>
          {(d) => d.length ? <ul>{d.map((s) => (
            <li key={s.id} className={item}>
              <span><strong className="font-semibold">{s.symbol}</strong> <span className="text-faint">{s.timeframe}</span></span>
              <SideTag side={s.direction} />
              <span className="figures text-soft">{s.score}</span>
              <span className="text-xs text-faint">{ago(s.closed_at)}</span>
            </li>))}</ul> : <Empty>Todavía no hay señales. El sistema revisa cada vela al cerrarse.</Empty>}
        </Result>
      )}
      {tab === "trades" && (
        <Result of={trades}>
          {(d) => d.trades.length ? <ul>{d.trades.slice(0, 8).map((t) => (
            <li key={t.id} className={item}>
              <strong className="font-semibold">{t.symbol}</strong>
              <span className="text-soft">{t.exit_label}</span>
              <span className={cx("figures", tone(t.pnl))}>{money(t.pnl, true)}</span>
              <span className="text-xs text-faint">{t.closed_at && dateTime(t.closed_at)}</span>
            </li>))}</ul> : <Empty>Todavía no hay operaciones cerradas.</Empty>}
        </Result>
      )}
      {tab === "alerts" && (
        <Result of={events}>
          {(d) => d.events.length ? <ul>{d.events.slice(0, 8).map((e) => (
            <li key={e.id} className={item}>
              <span className="min-w-0">{e.message}</span>
              <span className="shrink-0 text-xs text-faint">{ago(e.created_at)}</span>
            </li>))}</ul> : <Empty>Todavía no ha saltado ninguna alerta.</Empty>}
        </Result>
      )}
      {tab === "news" && (
        <Result of={news}>
          {(d) => d.length ? <ul>{d.map((n) => (
            <li key={n.id} className={item}>
              <a href={n.url} target="_blank" rel="noopener noreferrer" className="min-w-0 hover:text-info">{n.title} <span className="text-xs text-faint">{n.source}</span></a>
              <span className="shrink-0 text-xs text-faint">{ago(n.published_at)}</span>
            </li>))}</ul> : <Empty action={<Link href="/news" className="text-info hover:underline">Ver todas las noticias</Link>}>Ninguna noticia de las últimas 24 horas apunta a un suceso que suela mover el mercado.</Empty>}
        </Result>
      )}
    </Panel>
  );
}

export default function Dashboard() {
  const { symbol, setSymbol, timeframe, setTimeframe } = useSelection();
  const [visible, setVisible] = usePref<PanelId[]>("dashboard", ALL);
  const account = useAccount();
  const on = (p: PanelId) => visible.includes(p);
  return (
    <div className="space-y-3 p-3 lg:p-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold">Dashboard</h1>
        <details className="relative">
          <summary className="flex h-8 list-none items-center gap-1.5 rounded-sm border border-line px-2.5 text-xs hover:bg-raised [&::-webkit-details-marker]:hidden">
            <LayoutPanelLeft className="size-3.5" aria-hidden />
            Paneles
          </summary>
          <div className="absolute right-0 z-20 mt-1 w-56 space-y-1.5 rounded border border-line bg-raised p-3 shadow-xl shadow-black/40">
            {ALL.map((p) => (
              <label key={p} className="flex cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" className="accent-(--color-info-deep)" checked={on(p)} onChange={() => setVisible(on(p) ? visible.filter((x) => x !== p) : [...visible, p])} />
                {PANELS[p]}
              </label>
            ))}
          </div>
        </details>
      </div>
      {on("market") && <MarketStrip />}
      <div className={cx("grid gap-3", on("watchlist") && on("reading") ? "xl:grid-cols-[22rem_minmax(0,1fr)_19rem]" : on("watchlist") ? "xl:grid-cols-[22rem_minmax(0,1fr)]" : on("reading") && "xl:grid-cols-[minmax(0,1fr)_19rem]")}>
        {on("watchlist") && (
          <Panel title="Lista de seguimiento" flush aside={<Link href="/markets" className="text-info hover:underline">Añadir</Link>} className="order-2 xl:order-1">
            <Watchlist timeframe={timeframe} selected={symbol} onSelect={setSymbol} dense />
          </Panel>
        )}
        <div className="order-1 min-w-0 xl:order-2">
          <ChartPanel symbol={symbol} timeframe={timeframe} onSymbol={setSymbol} onTimeframe={setTimeframe} />
        </div>
        {on("reading") && symbol && <div className="order-3 min-w-0"><Reading symbol={symbol} timeframe={timeframe} /></div>}
      </div>
      <div className="grid items-start gap-3 xl:grid-cols-3">
        {on("account") && (
          <Panel title="Cartera simulada" flush aside={<Link href="/paper-trading" className="text-info hover:underline">Operar</Link>}>
            <Result of={account}>
              {(a) => (
                <>
                  <AccountStats a={a} className="border-b border-line p-4" />
                  <Positions positions={a.positions} compact />
                </>
              )}
            </Result>
          </Panel>
        )}
        {on("activity") && <ActivityPanel />}
        {on("movers") && <Movers onSelect={setSymbol} />}
      </div>
    </div>
  );
}
