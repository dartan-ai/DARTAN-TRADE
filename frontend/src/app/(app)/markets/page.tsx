"use client";

import { Plus, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";
import { AssetName } from "@/components/asset-logo";
import { GROUP_NAMES, THEME_NAMES, LiveChange, LivePrice, Watchlist } from "@/components/market";
import { Button, cx, Empty, Notice, Page, Panel, Result, TimeframePicker } from "@/components/ui";
import { api, useAction, useMarkets, useWatchlist } from "@/lib/api";
import { BASIS, compact, num, price, providerName } from "@/lib/format";
import { useSelection } from "@/lib/selection";
import type { AssetGroup } from "@/lib/types";

const GROUPS = Object.keys(GROUP_NAMES) as AssetGroup[];
const NOTES: Partial<Record<AssetGroup, string>> = {
  stock: "Son tokens de Kraken que siguen el precio de cada acción, no la acción en sí. Las más conocidas se negocian a todas horas; el resto cierra los fines de semana y los festivos. Muchas tienen poco volumen.",
  fund: "Son tokens de Kraken que siguen a fondos, y cada fondo sigue a un índice o a un sector.",
  metal: "Son tokens que siguen el precio del oro, la plata y otros metales, directamente o a través de un fondo.",
  forex: "Cuántos dólares cuesta cada moneda. Se mueven mucho menos que las criptomonedas, así que la comisión de la cuenta de práctica pesa más.",
};

export default function MarketsPage() {
  const router = useRouter();
  const { timeframe, setTimeframe, setSymbol, symbol } = useSelection();
  const [search, setSearch] = useState("");
  const [group, setGroup] = useState<AssetGroup>("crypto");
  const [theme, setTheme] = useState<keyof typeof THEME_NAMES | "">("");
  const text = useDeferredValue(search.trim());
  const markets = useMarkets(text, group, theme);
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
            <input className="field pl-9!" placeholder="Buscar: SpaceX, petróleo…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
        }
      >
        <div role="group" aria-label="Tipo de activo" className="flex gap-1 overflow-x-auto border-b border-line px-3 py-2">
          {GROUPS.map((g) => (
            <button
              key={g} type="button" aria-pressed={!text && g === group}
              onClick={() => { setGroup(g); setTheme(""); setSearch(""); }}
              className={cx("h-9 shrink-0 rounded-sm px-3 text-sm pointer-coarse:h-11", !text && g === group ? "bg-raised font-semibold text-brand" : "text-soft hover:bg-raised hover:text-ink")}
            >
              {GROUP_NAMES[g]}
            </button>
          ))}
        </div>
        {!text && group === "stock" && (
          <div role="group" aria-label="Sector" className="flex gap-2 overflow-x-auto px-4 pt-3">
            {(["", ...Object.keys(THEME_NAMES)] as (keyof typeof THEME_NAMES | "")[]).map((t) => (
              <button
                key={t} type="button" aria-pressed={t === theme} onClick={() => setTheme(t)}
                className={cx("h-8 shrink-0 rounded-full border px-3 text-xs pointer-coarse:h-11 pointer-coarse:text-sm", t === theme ? "border-brand text-brand" : "border-line text-soft hover:bg-raised hover:text-ink")}
              >
                {t ? THEME_NAMES[t] : "Todas"}
              </button>
            ))}
          </div>
        )}
        {!text && NOTES[group] && <p className="px-4 pt-3 text-sm text-soft">{NOTES[group]}</p>}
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
                        <td><button type="button" className="hover:text-info" onClick={() => go(q.symbol)}><AssetName symbol={q.symbol} /></button>{q.name && <span className="ml-2 text-xs text-faint">{q.name}</span>}{!q.open && <span className="ml-2 rounded-full bg-raised px-2 py-0.5 text-xs text-caution">Bolsa cerrada</span>}</td>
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
              <Empty>{text ? `Kraken no ofrece ahora ningún activo que coincida con «${text}».` : "No hay precios de este grupo ahora mismo."}</Empty>
            )
          }
        </Result>
      </Panel>
    </Page>
  );
}
