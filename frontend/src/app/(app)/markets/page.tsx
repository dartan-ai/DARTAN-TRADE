"use client";

import { Plus, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { LiveChange, LivePrice, Watchlist } from "@/components/market";
import { Button, Empty, Notice, Page, Panel, Result, TimeframePicker } from "@/components/ui";
import { api, useAction, useMarkets, useWatchlist } from "@/lib/api";
import { BASIS, compact, num, price, providerName } from "@/lib/format";
import { useSelection } from "@/lib/selection";

export default function MarketsPage() {
  const router = useRouter();
  const { timeframe, setTimeframe, setSymbol, symbol } = useSelection();
  const [search, setSearch] = useState("");
  const markets = useMarkets(useDeferredValue(search.trim()));
  const list = useWatchlist(timeframe);
  const add = useAction((s: string) => api("/watchlist", { method: "POST", body: { symbol: s } }), ["watchlist"]);
  const watched = new Set(list.data?.map((r) => r.symbol));
  const go = (s: string) => {
    setSymbol(s);
    router.push("/charts");
  };
  return (
    <Page title="Precios" intro="El sistema analiza y vigila los activos de tu lista. Añade hasta 30 desde la tabla de mercados.">
      <Panel title="Lista de seguimiento" flush aside={<TimeframePicker value={timeframe} onChange={setTimeframe} options={["15m", "1h", "4h", "1d"]} />}>
        <Watchlist timeframe={timeframe} selected={symbol} onSelect={go} />
      </Panel>
      {add.error && <Notice kind="error">{add.error.message}</Notice>}
      <Panel
        title="Todos los mercados" flush
        aside={
          <label className="relative block">
            <span className="sr-only">Buscar activo</span>
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2" aria-hidden />
            <input className="field pl-9!" placeholder="Buscar: BTC, ETH…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
        }
      >
        <Result of={markets}>
          {(d) =>
            d.rows.length ? (
              <div className="max-h-[36rem] overflow-auto">
                <table className="grid-table">
                  <thead className="sticky top-0 bg-panel">
                    <tr>
                      <th>Activo</th>
                      <th className="num">Precio</th>
                      <th className="num">Variación {BASIS[d.rows[0]!.change_basis]}</th>
                      <th className="num">Volumen 24 h</th>
                      <th className="num">Compra / venta</th>
                      <th className="num">Spread</th>
                      <th>Mercado</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {d.rows.map((q) => (
                      <tr key={q.symbol} className="hover:bg-raised/60">
                        <td><button type="button" className="hover:text-info" onClick={() => go(q.symbol)}><AssetName symbol={q.symbol} /></button></td>
                        <td className="num"><LivePrice symbol={q.symbol} quote={q} /></td>
                        <td className="num"><LiveChange symbol={q.symbol} fallback={q} /></td>
                        <td className="num text-soft">{compact(q.quote_volume)}</td>
                        <td className="num text-soft">{price(q.bid)} / {price(q.ask)}</td>
                        <td className="num text-soft">{q.spread_pct === null ? "–" : `${num(q.spread_pct, 3)} %`}</td>
                        <td className="text-xs text-faint">{q.simulated ? "simulado" : `${providerName(q.provider)}, ${q.market}`}</td>
                        <td className="num">
                          {watched.has(q.symbol) ? (
                            <span className="text-xs text-faint">En la lista</span>
                          ) : (
                            <Button small busy={add.isPending && add.variables === q.symbol} onClick={() => add.mutate(q.symbol)}>
                              <Plus className="size-3.5" aria-hidden /> Añadir
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty>Ningún mercado coincide con «{search}».</Empty>
            )
          }
        </Result>
      </Panel>
    </Page>
  );
}
