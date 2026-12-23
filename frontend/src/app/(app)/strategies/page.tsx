"use client";

import Link from "next/link";
import { useState } from "react";
import { VerdictTag } from "@/components/backtest";
import { SymbolSelect } from "@/components/market";
import { Button, cx, Field, Notice, Page, Panel, Result, TimeframePicker, Toggle } from "@/components/ui";
import { api, useAction, useBacktests, useStrategies, useStrategyPositions } from "@/lib/api";
import { ago, parseAmount, pct } from "@/lib/format";
import type { BacktestRow, StrategyInfo, Timeframe } from "@/lib/types";

const text = (v: number) => String(v).replace(".", ",");

function Card({ s, runs, open }: { s: StrategyInfo; runs: BacktestRow[]; open: number }) {
  const saved = s.config;
  const initial = () => Object.fromEntries(s.params.map((p) => [p.key, text(saved?.params[p.key] ?? p.default)]));
  const [params, setParams] = useState<Record<string, string>>(initial);
  const [tf, setTf] = useState<Timeframe>(saved?.timeframe ?? (s.timeframes.includes("4h") ? "4h" : s.timeframes[0]!));
  const [symbols, setSymbols] = useState<string[]>(saved?.symbols ?? []);
  const values = Object.fromEntries(Object.entries(params).map(([k, v]) => [k, parseAmount(v)]));
  const invalid = Object.values(values).some((v) => v === null);
  const changed =
    s.params.some((p) => values[p.key] !== (saved?.params[p.key] ?? p.default)) || (saved ? saved.timeframe !== tf || saved.symbols.join() !== symbols.join() : symbols.length > 0);
  const save = useAction(
    (enabled: boolean) => api(`/strategies/${s.key}`, { method: "PUT", body: { params: values, timeframe: tf, symbols, enabled } }),
    ["strategies", "strategy-positions"],
  );
  const enabled = saved?.enabled ?? false;
  const last = runs.filter((r) => r.summary?.[s.key]).slice(0, 3);
  return (
    <Panel
      title={s.name}
      aside={
        <>
          <span className={enabled ? "text-up" : undefined}>{enabled ? "Activa en la cuenta de práctica" : "Desactivada"}</span>
          <Toggle checked={enabled} label={`Ejecutar ${s.name} en la cuenta de práctica`} disabled={save.isPending || invalid || (!enabled && !symbols.length)} onChange={(v) => save.mutate(v)} />
        </>
      }
    >
      <div className="space-y-4">
        <div className="space-y-1.5 text-sm">
          <p>{s.summary}</p>
          <p className="text-soft"><span className="text-faint">Entra:</span> {s.entry}</p>
          <p className="text-soft"><span className="text-faint">Sale:</span> {s.exit}</p>
          <p className="text-soft"><span className="text-faint">Mercado:</span> {s.fits}</p>
        </div>
        <div className="border-t border-line pt-3">
          <h3 className="mb-1.5 text-xs font-medium text-soft">Últimas pruebas</h3>
          {last.length ? (
            <ul className="space-y-1 text-sm">
              {last.map((r) => {
                const x = r.summary![s.key]!;
                return (
                  <li key={r.id} className="flex flex-wrap justify-between gap-x-3">
                    <span>{r.symbol} {r.timeframe} <span className="text-xs text-faint">{x.trades} operaciones, {ago(r.created_at)}</span></span>
                    <span><span className="figures mr-3 text-soft">{pct(x.total_return, true)}</span><VerdictTag level={x.level} title={x.title} /></span>
                  </li>
                );
              })}
            </ul>
          ) : <p className="text-sm text-soft">Sin probar. No la actives sin haberla probado antes.</p>}
          <Link href={`/backtesting?strategy=${s.key}`} className="mt-2 inline-block text-sm text-info hover:underline">Probar con el pasado</Link>
        </div>
        <div className="space-y-3 border-t border-line pt-3">
          <h3 className="text-xs font-medium text-soft">Dónde se ejecuta</h3>
          <TimeframePicker value={tf} options={s.timeframes} onChange={setTf} />
          <div className="flex flex-wrap items-center gap-2">
            {symbols.map((x) => (
              <span key={x} className="inline-flex items-center gap-1.5 rounded-sm border border-line bg-raised py-1 pr-1 pl-2 text-xs">
                {x}
                <button type="button" aria-label={`Quitar ${x}`} className="px-1 text-faint hover:text-ink" onClick={() => setSymbols(symbols.filter((y) => y !== x))}>×</button>
              </span>
            ))}
            {symbols.length < 10 && <div className="w-40"><SymbolSelect value="" optional="Añadir activo" onChange={(x) => x && !symbols.includes(x) && setSymbols([...symbols, x])} /></div>}
          </div>
          {saved && Object.keys(saved.activity).length > 0 && (
            <ul className="space-y-1 text-xs text-soft">
              {Object.entries(saved.activity).map(([k, a]) => <li key={k}><strong className="font-medium text-ink">{k}.</strong> {a.text} <span className="text-faint">{ago(a.at)}</span></li>)}
            </ul>
          )}
          {!enabled && open > 0 && <Notice>Quedan {open} {open === 1 ? "posición abierta" : "posiciones abiertas"} de esta estrategia. Se cerrarán por su regla, stop u objetivo.</Notice>}
        </div>
        <details className="border-t border-line pt-3">
          <summary className="text-sm text-soft hover:text-ink">Parámetros</summary>
          <div className="mt-3 grid grid-cols-2 gap-3">
            {s.params.map((p) => (
              <Field key={p.key} label={p.label} hint={p.hint || `De ${text(p.min)} a ${text(p.max)}`} error={values[p.key] === null ? "Usa un número" : null}>
                {(id) => <input id={id} className="field" inputMode="decimal" value={params[p.key]} onChange={(e) => setParams({ ...params, [p.key]: e.target.value })} />}
              </Field>
            ))}
          </div>
          <Button small variant="quiet" className="mt-3" onClick={() => setParams(Object.fromEntries(s.params.map((p) => [p.key, text(p.default)])))}>Volver a los valores iniciales</Button>
        </details>
        {save.error && <Notice kind="error">{save.error.message}</Notice>}
        <div className={cx("flex items-center gap-3", !changed && "hidden")}>
          <Button variant="primary" small busy={save.isPending} disabled={invalid || (enabled && !symbols.length)} onClick={() => save.mutate(enabled)}>Guardar cambios</Button>
          <span className="text-xs text-faint">Hay cambios sin guardar</span>
        </div>
      </div>
    </Panel>
  );
}

export default function StrategiesPage() {
  const catalog = useStrategies();
  const runs = useBacktests();
  const open = useStrategyPositions();
  return (
    <Page
      title="Estrategias"
      intro="Reglas de entrada y salida que puedes ajustar, probar y ejecutar en la cuenta de práctica. Al activar una, compra y vende sola en la cuenta simulada cuando cierra una vela, y cada compra pasa por tus límites de riesgo."
    >
      <Notice action={<Link href="/bot" className="shrink-0 font-medium text-info hover:underline">Ir al bot</Link>}>
        Esta pantalla es para experimentar por tu cuenta. Si solo quieres que la aplicación opere sola, usa el Bot automático.
      </Notice>
      <Result of={catalog}>
        {(all) => (
          <div className="grid items-start gap-4 lg:grid-cols-2 2xl:grid-cols-3">
            {all.map((s) => <Card key={s.key} s={s} runs={runs.data ?? []} open={open.data?.[s.key] ?? 0} />)}
          </div>
        )}
      </Result>
    </Page>
  );
}
