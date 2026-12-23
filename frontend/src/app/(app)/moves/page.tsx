"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { AssetName } from "@/components/asset-logo";
import { cx, Empty, Page, Panel, Result, TrendTag } from "@/components/ui";
import { useMoves } from "@/lib/api";
import { ago, dateTime, num, pct, price, tone } from "@/lib/format";
import type { MoveAfter, MoveRow, MovesView } from "@/lib/types";

const count = (n: number) => n.toLocaleString("es-ES");
const wait = (h: number) => (h === 24 ? "Un día después" : "Una semana después");
const year = (t: number) => new Date(t * 1000).getUTCFullYear();

function Outcome({ rows, usual }: { rows: MoveAfter[]; usual: MoveAfter[] }) {
  return (
    <div className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
      {rows.map((r, i) => (
        <div key={r.h}>
          <p className="text-sm text-faint">{wait(r.h)}</p>
          <p className="mt-0.5"><strong className="figures text-lg font-semibold">{num(r.up, 0)} de cada 100</strong> estaban más arriba</p>
          <div className="relative mt-2 h-2 rounded-full bg-raised" aria-hidden>
            <div className="h-full rounded-full bg-info" style={{ width: `${r.up}%` }} />
            <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${usual[i]!.up}%` }} />
          </div>
          <p className="mt-1.5 text-xs text-faint">La raya marca un momento cualquiera: {num(usual[i]!.up, 0)} de cada 100.</p>
          <p className="mt-1 text-sm text-soft">Lo típico fue {pct(r.mid, true, 1)}. Uno de cada diez perdió más de un {pct(Math.abs(r.low), false, 0).replace(" ", "\u00a0")}.</p>
        </div>
      ))}
    </div>
  );
}

const LESSON = {
  up_strong: "Una subida así no dice casi nada de lo que viene después: es parecido a comprar en un momento cualquiera.",
  up_huge: "Después de una subida tan grande, lo más habitual fue que el precio bajara. Comprar en plena subida solía salir mal.",
  down_strong: "Una bajada así no anuncia un rebote: subir o bajar después fue casi como lanzar una moneda.",
  down_huge: "Tras una bajada tan grande hubo rebotes fuertes y también más caídas. No se puede saber cuál toca.",
  usual: "",
} as const;

const TITLE = { up_strong: "Subidas fuertes", up_huge: "Subidas muy fuertes", down_strong: "Bajadas fuertes", down_huge: "Bajadas muy fuertes", usual: "" } as const;

function Card({ m }: { m: MoveRow }) {
  return (
    <li className="border-b border-line/60 p-4 last:border-b-0 lg:px-5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <AssetName symbol={m.symbol} short />
        <span className="text-xs text-faint" title={dateTime(m.time)}>Detectada {ago(m.time)}</span>
      </div>
      <p className="mt-2"><span className={cx("figures text-2xl font-semibold", tone(m.change_pct))}>{pct(m.change_pct, true, 1)}</span> <span className="text-soft">en 24 horas, {num(m.times, 1)} veces lo normal</span></p>
      {m.now !== null && <p className="figures mt-1 text-sm text-soft">Desde el aviso: <span className={tone(m.since_pct)}>{pct(m.since_pct, true, 1)}</span>. Ahora está a {price(m.now)}.</p>}
      <div className="mt-3 grid gap-x-6 gap-y-4 md:grid-cols-2">
        <div>
          <h3 className="text-sm font-semibold">Qué se ve</h3>
          <ul className="mt-1.5 space-y-1.5 text-sm text-soft">{m.facts.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold">Noticias de esas horas</h3>
          {m.news.length ? (
            <>
              <ul className="mt-1.5 space-y-1.5 text-sm">
                {m.news.map((n) => (
                  <li key={n.url}><a href={n.url} target="_blank" rel="noopener noreferrer" className="hover:text-info">{n.title} <ExternalLink className="inline size-3 text-faint" aria-label="(se abre en otra pestaña)" /></a> <span className="text-xs text-faint">{n.source}, {ago(n.published_at)}</span></li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-faint">Coinciden en el tiempo. Eso no prueba que sean la causa.</p>
            </>
          ) : <p className="mt-1.5 text-sm text-soft">Ninguna sobre ella en las fuentes de la aplicación. No se sabe por qué se mueve.</p>}
        </div>
      </div>
    </li>
  );
}

/** Los movimientos parecidos comparten la misma estadística: se cuenta una vez, antes de la lista. */
function Group({ moves, d }: { moves: MoveRow[]; d: MovesView }) {
  const { group, side } = moves[0]!;
  const rows = d.evidence.after[group];
  return (
    <Panel title={<TrendTag direction={side}>{TITLE[group]}</TrendTag>} aside={`Últimas ${d.recent_hours} horas`} flush>
      <div className="border-b border-line bg-raised/40 p-4 lg:p-5">
        <h3 className="text-sm text-soft">Qué ha solido pasar después</h3>
        <p className="mb-4 mt-1 max-w-[70ch] font-medium">{LESSON[group]}</p>
        <Outcome rows={rows} usual={d.evidence.after.usual} />
        <p className="mt-3 text-xs text-faint">{count(rows[0]!.n)} casos parecidos en {d.evidence.coins} criptomonedas, de {year(d.evidence.from)} a {year(d.evidence.to)}.</p>
      </div>
      <ul>{moves.map((m) => <Card key={m.symbol} m={m} />)}</ul>
    </Panel>
  );
}

function Now({ d }: { d: MovesView }) {
  if (!d.now.length) return <Empty>Aún no hay ninguna revisada.</Empty>;
  const top = d.limits.huge;
  return (
    <>
      <ul className="py-1">
        {d.now.map((r) => (
          <li key={r.symbol} className="grid grid-cols-[6rem_minmax(0,1fr)_4.5rem] items-center gap-3 px-4 py-2 text-sm lg:px-5">
            <AssetName symbol={r.symbol} short />
            <span className="relative h-2 rounded-full bg-raised" role="img" aria-label={`${num(r.times, 1)} veces lo normal`} title={`${num(r.times, 1)} veces lo normal (${pct(r.usual_pct, false, 1)})`}>
              <span className={cx("block h-full rounded-full", r.change_pct > 0 ? "bg-up" : "bg-down")} style={{ width: `${Math.min(100, (r.times / top) * 100)}%` }} />
              <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${(d.limits.strong / top) * 100}%` }} aria-hidden />
            </span>
            <span className={cx("figures text-right", tone(r.change_pct))}>{pct(r.change_pct, true, 1)}</span>
          </li>
        ))}
      </ul>
      <p className="border-t border-line px-4 py-3 text-xs text-faint lg:px-5">La barra compara el cambio de 24 horas con lo normal en cada una. La raya es donde empieza a ser fuerte: {num(d.limits.strong, 0)} veces lo normal, y al menos un {num(d.limits.min_pct, 0)} %.{d.without_history.length > 0 && ` Sin historia suficiente: ${d.without_history.join(", ")}.`}</p>
    </>
  );
}

function Tested({ d }: { d: MovesView }) {
  const e = d.evidence;
  const [least, most] = [Math.min(...e.rules.map((r) => r.final)), Math.max(...e.rules.map((r) => r.final))];
  return (
    <Panel title="¿Se gana dinero operando esto?" flush>
      <div className="max-w-[80ch] space-y-2 p-4 text-sm text-soft lg:p-5">
        <p className="text-base font-semibold text-ink">En la prueba, no. Por eso el bot no compra ni vende con estos avisos.</p>
        <p>Se probaron {e.rules.length} formas de hacerlo con precios reales de {year(e.rules_from)} a {year(e.rules_to) - 1}, incluidas las criptomonedas que se hundieron. Empezando con {num(e.budget, 0)} dólares ficticios, todas acabaron entre {least} y {most}.</p>
        <p>Cada operación cuesta alrededor de un {num(e.cost_pct, 0)} % entre comisiones y diferencia de precios, más de lo que se movía el precio a favor de media.</p>
      </div>
      <details className="border-t border-line">
        <summary className="min-h-11 content-center px-4 text-sm font-medium lg:px-5">Ver las {e.rules.length} pruebas</summary>
        <div className="overflow-x-auto">
          <table className="grid-table">
            <thead><tr><th>Qué se hacía</th><th>Se cerraba a</th><th className="num">Operaciones</th><th className="num">Con ganancia</th><th className="num">Media por operación</th></tr></thead>
            <tbody>{e.rules.map((r) => <tr key={`${r.name}${r.hours}`}><td>{r.name}</td><td>{r.hours === 24 ? "1 día" : "1 semana"}</td><td className="num">{count(r.trades)}</td><td className="num">{pct(r.win_rate, false, 0)}</td><td className={cx("num", tone(r.mean_pct))}>{pct(r.mean_pct, true, 1)}</td></tr>)}</tbody>
          </table>
        </div>
      </details>
    </Panel>
  );
}

const groups = (moves: MoveRow[]) => [...new Set(moves.map((m) => m.group))].map((g) => moves.filter((m) => m.group === g));

export default function MovesPage() {
  const moves = useMoves();
  return (
    <Page title="Movimientos fuertes" intro="Criptomonedas que han subido o bajado mucho más de lo normal en 24 horas, y qué ha solido pasar después. Es información, no un consejo de compra." actions={<Link href="/alerts" className="inline-flex min-h-11 items-center text-sm text-info hover:underline">Mis avisos</Link>}>
      <Result of={moves}>
        {(d) => (
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-5">
              {groups(d.moves).map((g) => <Group key={g[0]!.group} moves={g} d={d} />)}
              {!d.moves.length && <Panel title={`Últimas ${d.recent_hours} horas`} flush><Empty>{d.checked_at ? "Ninguna se ha movido mucho más de lo normal. Te avisará si ocurre." : "Está haciendo la primera revisión. Tarda alrededor de un minuto."}</Empty></Panel>}
              <Tested d={d} />
            </div>
            <Panel title="Cómo está cada una" flush aside={d.checked_at ? `Revisadas ${ago(d.checked_at)}` : "Revisando"}><Now d={d} /></Panel>
          </div>
        )}
      </Result>
    </Page>
  );
}
