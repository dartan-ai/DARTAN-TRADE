"use client";

import { OctagonX } from "lucide-react";
import { useState } from "react";
import { Button, Confirm, cx, Field, Notice, Page, Panel, Result } from "@/components/ui";
import { api, useAccount, useAction, useRisk } from "@/lib/api";
import { fullDateTime, money, num, pct } from "@/lib/format";
import type { Risk, RiskSettings } from "@/lib/types";

const FIELDS: { key: keyof RiskSettings; label: string; hint: string; max: number; int?: boolean }[] = [
  { key: "risk_per_trade_pct", label: "Riesgo por operación (%)", hint: "Pérdida máxima si salta el stop, con comisiones. 0,5 es un valor de simulación, no una recomendación.", max: 5 },
  { key: "daily_loss_limit_pct", label: "Pérdida diaria máxima (%)", hint: "Al alcanzarla se bloquean las órdenes hasta las 00:00 UTC.", max: 20 },
  { key: "max_drawdown_pct", label: "Drawdown máximo (%)", hint: "Caída desde el máximo de la cuenta. Exige rearmar a mano.", max: 50 },
  { key: "max_open_positions", label: "Posiciones simultáneas", hint: "Número máximo de posiciones abiertas.", max: 50, int: true },
  { key: "max_total_exposure_pct", label: "Exposición total (%)", hint: "Parte del capital que puede estar invertida.", max: 100 },
  { key: "max_asset_exposure_pct", label: "Exposición por activo (%)", hint: "Límite para un solo activo.", max: 100 },
  { key: "max_correlated_exposure_pct", label: "Exposición correlacionada (%)", hint: "Límite conjunto de los activos que se mueven a la vez.", max: 100 },
  { key: "correlation_threshold", label: "Umbral de correlación (0 a 1)", hint: "Se mide con rendimientos de 1 h de los últimos 7 días.", max: 1 },
];

function Meter({ label, value, limit }: { label: string; value: number; limit: number }) {
  const share = Math.min(100, (value / limit) * 100);
  return (
    <div className="figures">
      <div className="flex justify-between gap-2 text-sm"><span className="text-soft">{label}</span><span><strong className="font-semibold">{pct(value)}</strong> <span className="text-faint">de {pct(limit)}</span></span></div>
      <div className="mt-1.5 h-2 rounded-r-sm bg-raised" role="meter" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={limit}>
        <div className={cx("h-full rounded-r-sm", share >= 100 ? "bg-down" : share >= 75 ? "bg-caution" : "bg-info")} style={{ width: `${share}%` }} />
      </div>
    </div>
  );
}

function SettingsForm({ risk }: { risk: Risk }) {
  const [form, setForm] = useState(() => Object.fromEntries(FIELDS.map((f) => [f.key, String(risk.settings[f.key]).replace(".", ",")])) as Record<keyof RiskSettings, string>);
  const parse = (f: (typeof FIELDS)[number]) => {
    const raw = form[f.key].trim().replace(",", ".");
    const v = /^\d+(\.\d+)?$/.test(raw) ? Number(raw) : NaN;
    const ok = Number.isFinite(v) && v <= f.max && (f.key === "correlation_threshold" ? v >= 0 : v > 0) && (!f.int || Number.isInteger(v));
    return ok ? v : null;
  };
  const values = Object.fromEntries(FIELDS.map((f) => [f.key, parse(f)])) as Record<keyof RiskSettings, number | null>;
  const invalid = Object.values(values).some((v) => v === null);
  const changed = FIELDS.some((f) => values[f.key] !== risk.settings[f.key]);
  const save = useAction(() => api<Risk>("/risk", { method: "PUT", body: values }), ["risk", "preview"]);
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (!invalid) save.mutate(undefined); }} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label} hint={f.hint} error={values[f.key] === null ? `Valor no válido. Máximo ${num(f.max, 0)}.` : null}>
            {(id) => <input id={id} className="field" inputMode="decimal" value={form[f.key]} onChange={(e) => { setForm({ ...form, [f.key]: e.target.value }); save.reset(); }} />}
          </Field>
        ))}
      </div>
      {save.error && <Notice kind="error">{save.error.message}</Notice>}
      {save.isSuccess && !changed && <Notice>Límites guardados. Se aplican desde la siguiente orden.</Notice>}
      <Button type="submit" variant="primary" busy={save.isPending} disabled={invalid || !changed}>Guardar límites</Button>
    </form>
  );
}

export default function RiskPage() {
  const risk = useRisk();
  const account = useAccount();
  const [confirm, setConfirm] = useState(false);
  const refresh = ["risk", "account", "trades", "equity"];
  const stop = useAction(() => api<{ closed: number[]; failed: { id: number; error: string }[] }>("/risk/emergency-stop", { method: "POST" }), refresh, () => setConfirm(false));
  const resume = useAction(() => api("/risk/resume", { method: "POST" }), refresh);
  const rearm = useAction(() => api("/risk/rearm", { method: "POST" }), refresh);
  const open = account.data?.positions.length ?? 0;
  return (
    <Page
      title="Límites de riesgo"
      intro="Toda orden pasa por estos límites. Si incumple uno, se rechaza y queda registrada."
      actions={<Button variant="danger" onClick={() => setConfirm(true)}><OctagonX className="size-4" aria-hidden /> Parada de emergencia</Button>}
    >
      <Result of={risk}>
        {(r) => (
          <>
            {r.kill_switch && <Notice kind="error" action={<Button small busy={resume.isPending} onClick={() => resume.mutate(undefined)}>Reanudar operativa</Button>}><strong>Parada de emergencia activa.</strong> No se admiten órdenes nuevas.</Notice>}
            {r.breaker_reason && (
              <Notice kind="error" action={r.breaker_until ? undefined : <Button small busy={rearm.isPending} onClick={() => rearm.mutate(undefined)}>Rearmar</Button>}>
                <strong>Circuit breaker activo.</strong> {r.breaker_reason}. {r.breaker_until ? `Se levanta el ${fullDateTime(r.breaker_until)}.` : "Al rearmar, el capital actual pasa a ser el nuevo máximo de referencia."}
              </Notice>
            )}
            {(resume.error ?? rearm.error) && <Notice kind="error">{(resume.error ?? rearm.error)?.message}</Notice>}
            {!!stop.data?.failed.length && <Notice kind="error">No se pudieron cerrar {stop.data.failed.length} posiciones: {stop.data.failed[0]?.error}. Repite la parada cuando haya datos.</Notice>}
            <div className="grid items-start gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
              <Panel title="Uso actual" aside={`Capital ${money(r.usage.equity)}`}>
                <div className="space-y-5">
                  <Meter label="Pérdida de hoy (UTC)" value={r.usage.daily_loss_pct} limit={r.settings.daily_loss_limit_pct} />
                  <Meter label="Drawdown" value={r.usage.drawdown_pct} limit={r.settings.max_drawdown_pct} />
                  <Meter label="Exposición total" value={r.usage.exposure_pct} limit={r.settings.max_total_exposure_pct} />
                  <p className="text-sm text-soft">Posiciones abiertas: {r.usage.open_positions} de {r.settings.max_open_positions}. Riesgo por operación: {money((r.usage.equity * r.settings.risk_per_trade_pct) / 100)}.</p>
                </div>
              </Panel>
              <Panel title="Límites"><SettingsForm risk={r} /></Panel>
            </div>
          </>
        )}
      </Result>
      <Confirm open={confirm} title="Activar la parada de emergencia" action="Cerrar todo y bloquear" busy={stop.isPending} error={stop.error?.message} onConfirm={() => stop.mutate(undefined)} onClose={() => { setConfirm(false); }}>
        <p>Se bloquean las órdenes nuevas y se {open === 1 ? "cierra la posición simulada abierta" : `cierran las ${open} posiciones simuladas abiertas`} al precio actual. El cierre no se puede deshacer.</p>
      </Confirm>
    </Page>
  );
}
