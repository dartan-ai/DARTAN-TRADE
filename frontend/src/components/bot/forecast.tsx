"use client";

import { AssetName } from "@/components/asset-logo";
import { Side } from "@/components/bot/shared";
import { cx, Notice, Panel } from "@/components/ui";
import { useForecast } from "@/lib/api";
import { num, pct, shortDateTime, tone } from "@/lib/format";
import type { ForecastView } from "@/lib/types";

type Row = ForecastView["recent"][number];

const would = (r: Row) => (r.ai && r.way ? "Entrarían la IA y las reglas de antes" : r.ai ? "Solo entraría la IA" : r.way ? "Solo entrarían las reglas de antes" : "No entraría ninguna");

function Score({ name, of }: { name: string; of: ForecastView["ai"] }) {
  return (
    <div className="rounded-xl border border-line p-4">
      <p className="text-sm text-soft">{name}</p>
      {!of?.trades ? <p className="mt-1 text-sm">Todavía no ha terminado ninguna de las que habría abierto.</p> : (
        <>
          <p className={cx("figures mt-1 text-xl font-semibold", tone(of.mean_pct))}>{pct(of.mean_pct, true)} <span className="text-sm font-normal text-soft">de media por operación</span></p>
          <p className="figures mt-1 text-sm text-soft">Habría ganado {num(of.wins, 0)} de {num(of.trades, 0)}</p>
        </>
      )}
    </div>
  );
}

/** Cómo va la IA con precios nuevos frente a las reglas de antes. */
export function ForecastTest() {
  const { data: f, error } = useForecast();
  if (!f) return error ? <div className="mb-5"><Notice kind="error">No se ha podido cargar cómo va la IA: {error.message}</Notice></div> : null;
  return (
    <div className="mb-5">
      <Panel title="¿Acierta la IA con precios nuevos?">
        <p className="max-w-[80ch]">{f.headline}</p>
        <div role="progressbar" aria-label="Predicciones terminadas" aria-valuemin={0} aria-valuemax={f.needed} aria-valuenow={f.closed} className="mt-3 h-2 overflow-hidden rounded-full bg-raised">
          <div className="h-2 rounded-full bg-brand" style={{ width: `${(f.closed / f.needed) * 100}%` }} />
        </div>
        <p className="figures mt-1.5 text-xs text-faint">
          {num(f.closed, 0)} de {num(f.needed, 0)} terminadas, {num(f.open, 0)} esperando.{f.since !== null && ` Empezó el ${shortDateTime(f.since)}.`}
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Score name="Lo que habría abierto la IA" of={f.ai} />
          <Score name="Lo que habrían abierto las reglas de antes" of={f.way} />
        </div>
        <details className="mt-4 border-t border-line pt-3">
          <summary className="min-h-11 py-2 text-sm font-medium">Ver las últimas predicciones y cómo se decide</summary>
          <div className="max-w-[80ch] space-y-2 pb-3 text-sm text-soft">
            <p>Cuando una de las 12 criptomonedas cumple una condición más, la IA apunta cuánto espera ganar, después de costes y sin dinero prestado. Entraría solo si espera ganar. Después se mira cómo acabó de verdad.</p>
            <p>Pasa la prueba si, con {num(f.needed, 0)} terminadas, gana dinero de media y supera a las reglas de antes por más de lo que puede explicar la suerte. Antes de eso, estas cifras no dicen quién es mejor. La regla se escribió antes de empezar.</p>
            <p>Al principio las cifras salen peor de lo que son: las que pierden suelen acabar antes que las que ganan.</p>
            <p>Los bots ya operan con esta IA, y esto cuenta aparte todas las ocasiones que ve, también las que no caben en su dinero. Mirando cada ocasión suelta, con precios de 2021 a 2026 dio casi lo mismo que las reglas de antes. En cuentas completas, que reparten el dinero y se quedan con las mejores, la IA salió mejor.</p>
          </div>
          {f.recent.length > 0 && (
            <ul className="max-h-96 overflow-y-auto border-t border-line">
              {f.recent.map((r) => (
                <li key={r.id} className="flex items-baseline justify-between gap-3 border-b border-line/60 py-3 text-sm last:border-b-0">
                  <span className="min-w-0">
                    <span className="flex items-center gap-2"><AssetName symbol={r.symbol} short /><Side side={r.side} /></span>
                    <span className="mt-1 block text-xs text-faint">{would(r)}. {shortDateTime(r.at)}{r.late && ". Calculada más tarde"}</span>
                  </span>
                  <span className="figures shrink-0 text-right">
                    <span className="block text-xs text-soft">Esperaba {pct(r.expected_pct, true, 1)}</span>
                    <span className={cx("block font-semibold", r.result_pct === null ? "text-soft" : tone(r.result_pct))}>{r.result_pct === null ? "Esperando" : pct(r.result_pct, true, 1)}</span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </details>
      </Panel>
    </div>
  );
}
