"use client";

import { LayoutPanelLeft } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { Positions } from "@/components/account";
import { ChartPanel } from "@/components/chart-panel";
import { StartCard } from "@/components/help/start";
import { Watchlist } from "@/components/market";
import { EvidenceScale, PointsTo } from "@/components/reading";
import { cx, Empty, Notice, Panel, Result, Stat, TrendTag } from "@/components/ui";
import { useAccount, useAnalysis, useEvents, useMe, useNews, useOverview, useSignals, useTrades } from "@/lib/api";
import { ago, BASIS, base, compact, dateTime, money, pct, providerName, tone } from "@/lib/format";
import { usePref } from "@/lib/prefs";
import { useSelection } from "@/lib/selection";
import type { Overview, Quote } from "@/lib/types";

const PANELS = { account: "Cuenta de práctica", market: "Cómo va el mercado", watchlist: "Tus criptomonedas", reading: "Lectura de la criptomoneda", movers: "Subidas y bajadas", activity: "Actividad" } as const;
type PanelId = keyof typeof PANELS;
const ALL = Object.keys(PANELS) as PanelId[];

function Balance({ currency }: { currency: string }) {
  const account = useAccount();
  return (
    <section aria-labelledby="saldo" className="flex min-w-0 flex-col rounded-2xl border border-line bg-panel p-5 lg:p-6">
      <Result of={account}>
        {(a) => (
          <>
            <h2 id="saldo" className="text-sm text-soft">Tu cuenta de práctica</h2>
            <p className="figures mt-1 text-4xl font-bold tracking-tight lg:text-5xl">
              {money(a.equity)} <span className="text-lg font-medium text-faint">{currency}</span>
            </p>
            <p className="mt-2 text-sm text-soft">
              {Math.abs(a.total_pnl) < 0.005 ? (
                <>Empezaste con {money(a.initial_capital)} y sigues igual.</>
              ) : (
                <>
                  Has {a.total_pnl > 0 ? "ganado" : "perdido"}{" "}
                  <strong className={cx("font-semibold", tone(a.total_pnl))}>{money(Math.abs(a.total_pnl))} ({pct(a.total_pnl_pct, true)})</strong> desde que empezaste.
                </>
              )}
            </p>
            <dl className="figures mt-5 grid grid-cols-3 gap-3 border-t border-line pt-4 text-sm">
              <div><dt className="text-faint">Hoy</dt><dd className={cx("mt-0.5 font-semibold", tone(a.day_pnl))}>{money(a.day_pnl, true)}</dd></div>
              <div><dt className="text-faint">Sin invertir</dt><dd className="mt-0.5 font-semibold">{money(a.cash)}</dd></div>
              <div><dt className="text-faint">Invertido</dt><dd className="mt-0.5 font-semibold">{money(a.invested)}</dd></div>
            </dl>
            <div className="mt-5 flex flex-wrap gap-2">
              <Link href="/paper-trading" className="inline-flex h-12 flex-1 items-center justify-center whitespace-nowrap rounded-sm bg-brand px-5 font-semibold text-on-brand transition-colors hover:bg-brand-hover active:opacity-75 sm:flex-none">Practicar una compra</Link>
              <Link href="/portfolio" className="inline-flex h-12 flex-1 items-center justify-center whitespace-nowrap rounded-sm border border-line px-5 font-medium hover:bg-raised active:opacity-75 sm:flex-none">Ver mi cartera</Link>
            </div>
            <p className="mt-4 text-sm text-faint">Es dinero ficticio. Sirve para aprender sin arriesgar el tuyo.</p>
          </>
        )}
      </Result>
    </section>
  );
}

function MarketStrip() {
  const o = useOverview();
  return (
    <Panel title="Cómo va el mercado" flush>
      <Result of={o}>
        {(d) => (
          <div className="grid grid-cols-2 gap-x-4 gap-y-5 p-4 lg:p-5">
            {d.global.available ? (
              <>
                <Stat label="Valor de todas las criptos" value={`${compact(d.global.market_cap_usd)} USD`} sub={<span className={tone(d.global.market_cap_change_24h)}>{pct(d.global.market_cap_change_24h, true)} en 24 h</span>} />
                <Stat label="Negociado en 24 h" value={`${compact(d.global.volume_usd)} USD`} sub={d.global.source} />
                <Stat label="Peso de Bitcoin" value={pct(d.global.btc_dominance, false, 1)} sub="del valor total" />
              </>
            ) : (
              <div className="col-span-2">
                <div className="text-sm text-faint">Valor total del mercado y peso de Bitcoin</div>
                <p className="mt-1 text-sm text-soft">Sin datos. {d.global.reason}.</p>
              </div>
            )}
            <Stat label={`Negociado en ${providerName(d.provider)}, 24 h`} value={compact(d.provider_volume)} sub={`${d.markets} mercados`} />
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
            <button type="button" onClick={() => onSelect(q.symbol)} className="flex w-full items-center justify-between gap-2 px-4 py-2 hover:bg-raised">
              <AssetName symbol={q.symbol} short />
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
                <p className="font-medium">{d.evaluation.direction ? <PointsTo side={d.evaluation.direction} /> : "Sin señal"}</p>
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

const TABS = { signals: "Señales", trades: "Operaciones", alerts: "Avisos", news: "Noticias" } as const;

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
              <span><AssetName symbol={s.symbol} short /> <span className="text-faint">{s.timeframe}</span></span>
              <PointsTo side={s.direction} />
              <span className="figures text-soft">{s.score}</span>
              <span className="text-xs text-faint">{ago(s.closed_at)}</span>
            </li>))}</ul> : <Empty>Todavía no hay señales. El sistema revisa cada vela al cerrarse.</Empty>}
        </Result>
      )}
      {tab === "trades" && (
        <Result of={trades}>
          {(d) => d.trades.length ? <ul>{d.trades.slice(0, 8).map((t) => (
            <li key={t.id} className={item}>
              <AssetName symbol={t.symbol} short />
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
            </li>))}</ul> : <Empty>Todavía no ha saltado ningún aviso.</Empty>}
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
  const me = useMe();
  const on = (p: PanelId) => visible.includes(p);
  const currency = symbol.split("/")[1] ?? "USD";
  return (
    <div className="mx-auto w-full max-w-[1600px] space-y-5 p-4 lg:p-8">
      <div className="flex items-center justify-between gap-3">
        <h1 className="min-w-0 truncate text-2xl font-bold tracking-tight lg:text-3xl">Hola, {me.data?.username}</h1>
        <details className="relative shrink-0" onKeyDown={(e) => e.key === "Escape" && e.currentTarget.removeAttribute("open")}>
          <summary className="flex h-9 list-none items-center gap-2 rounded-sm border border-line px-3 text-sm text-soft hover:bg-raised hover:text-ink pointer-coarse:h-11 [&::-webkit-details-marker]:hidden">
            <LayoutPanelLeft className="size-4" aria-hidden />
            Personalizar
          </summary>
          <div className="absolute right-0 z-20 mt-1 w-64 rounded-xl border border-line bg-raised p-2 shadow-xl shadow-black/40">
            {ALL.map((p) => (
              <label key={p} className="flex min-h-10 cursor-pointer items-center gap-2.5 rounded-sm px-2 text-sm hover:bg-panel">
                <input type="checkbox" className="size-4 accent-(--color-brand)" checked={on(p)} onChange={() => setVisible(on(p) ? visible.filter((x) => x !== p) : [...visible, p])} />
                {PANELS[p]}
              </label>
            ))}
          </div>
        </details>
      </div>

      <StartCard />

      {(on("account") || on("market")) && (
        <div className={cx("grid gap-5", on("account") && on("market") && "lg:grid-cols-2")}>
          {on("account") && <Balance currency={currency} />}
          {on("market") && <MarketStrip />}
        </div>
      )}

      <div className={cx("grid gap-5", (on("watchlist") || on("account")) && "items-start xl:grid-cols-[25rem_minmax(0,1fr)]")}>
        {(on("watchlist") || on("account")) && (
          <div className="flex min-w-0 flex-col gap-5">
            {on("watchlist") && (
              <Panel title="Tus criptomonedas" flush aside={<Link href="/markets" className="inline-flex min-h-9 items-center text-sm text-info hover:underline">Añadir</Link>}>
                <Watchlist timeframe={timeframe} selected={symbol} onSelect={setSymbol} dense />
              </Panel>
            )}
            {on("account") && (
              <Panel title="Lo que tienes comprado" flush aside={<Link href="/portfolio" className="inline-flex min-h-9 items-center text-sm text-info hover:underline">Ver todo</Link>}>
                <Result of={account}>{(a) => <Positions positions={a.positions} compact />}</Result>
              </Panel>
            )}
          </div>
        )}
        <ChartPanel symbol={symbol} timeframe={timeframe} onSymbol={setSymbol} onTimeframe={setTimeframe} />
      </div>

      <div className={cx("grid items-start gap-5", on("reading") && symbol && (on("activity") || on("movers")) && "lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]")}>
        {on("reading") && symbol && <Reading symbol={symbol} timeframe={timeframe} />}
        {(on("activity") || on("movers")) && (
          <div className="flex min-w-0 flex-col gap-5">
            {on("activity") && <ActivityPanel />}
            {on("movers") && <Movers onSelect={setSymbol} />}
          </div>
        )}
      </div>
    </div>
  );
}
