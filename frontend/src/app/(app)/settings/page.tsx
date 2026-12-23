"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Backups } from "@/components/settings/backups";
import { Telegram } from "@/components/settings/telegram";
import { TwoSteps } from "@/components/settings/two-steps";
import { Button, Confirm, Field, Notice, Page, Panel, Result } from "@/components/ui";
import { api, useAccount, useAction, useStatus } from "@/lib/api";
import { ago, fullDateTime, num, parseDecimal } from "@/lib/format";
import type { Account } from "@/lib/types";

function Connections() {
  const status = useStatus();
  return (
    <Panel title="Conexiones">
      <Result of={status}>
        {(s) => (
          <ul className="space-y-4 text-sm">
            {s.providers.map((p) => (
              <li key={p.name}>
                <div className="flex items-center justify-between gap-3">
                  <span className="font-medium">{p.label} <span className="text-xs font-normal text-faint">prioridad {p.priority}</span></span>
                  <span className={p.ok === null ? "text-faint" : p.ok ? "text-up" : "text-down"}>{p.ok === null ? "Sin usar todavía" : p.ok ? (p.streaming ? "En directo" : "Disponible") : "Sin conexión"}</span>
                </div>
                <p className="break-words text-xs text-faint">{p.error ?? (p.last_success ? `Última respuesta ${ago(p.last_success)}` : "Se consultará cuando haga falta")}</p>
              </li>
            ))}
            <li className="border-t border-line pt-4 text-xs text-faint">
              Versión {s.version}, base de datos {s.database === "sqlite" ? "SQLite (desarrollo)" : "PostgreSQL"}, caché {s.store === "redis" ? "Redis" : "en memoria"}. {s.last_scan ? `Última revisión de velas ${ago(s.last_scan)}.` : "Primera revisión de velas en curso."}
            </li>
          </ul>
        )}
      </Result>
    </Panel>
  );
}

function Direccion({ url }: { url: string }) {
  return <p className="select-all break-all rounded-sm border border-line bg-ground px-3 py-2.5 text-lg font-semibold text-ink">{url.replace("http://", "")}</p>;
}

function Mobile() {
  const status = useStatus();
  return (
    <Panel title="Usar en el móvil">
      <Result of={status}>
        {(s) => (
          <div className="space-y-3 text-sm text-soft">
            {s.remote_url && (
              <>
                <p>Desde cualquier sitio, con <strong className="text-ink">Tailscale</strong> encendido en el móvil, escribe esta dirección en la app de Dartan Trade:</p>
                <Direccion url={s.remote_url} />
                <p>La conexión va cifrada y solo entran los dispositivos de tu cuenta de Tailscale. El PC tiene que estar encendido.</p>
              </>
            )}
            {s.mobile_url && (
              <>
                <p>Conecta el móvil a la misma wifi que este PC, abre la app de Dartan Trade y pulsa <strong className="text-ink">Buscar mi PC</strong>. Si no lo encuentra, escribe esta dirección:</p>
                <Direccion url={s.mobile_url} />
                <p>El PC tiene que estar encendido. En esta red la conexión no va cifrada: úsala solo en tu wifi de casa.</p>
              </>
            )}
            {!s.mobile_url && !s.remote_url && (
              <p>Ahora solo se puede abrir desde este PC. En la carpeta de Dartan Trade de tu PC, haz doble clic en <strong className="text-ink">movil.cmd</strong> para usarla en tu wifi, o en <strong className="text-ink">remoto.cmd</strong> para usarla también fuera de casa.</p>
            )}
          </div>
        )}
      </Result>
    </Panel>
  );
}

function PaperReset({ a }: { a: Account }) {
  const [capital, setCapital] = useState(String(a.initial_capital));
  const [fee, setFee] = useState(String(a.fee_pct).replace(".", ","));
  const [slip, setSlip] = useState(String(a.slippage_bps).replace(".", ","));
  const [ask, setAsk] = useState(false);
  const n = (raw: string) => (raw.trim() === "0" ? 0 : parseDecimal(raw));
  const v = { initial_capital: n(capital), fee_pct: n(fee), slippage_bps: n(slip) };
  const bad = v.initial_capital === null || v.initial_capital < 100 || v.fee_pct === null || v.fee_pct > 5 || v.slippage_bps === null || v.slippage_bps > 500;
  const reset = useAction(() => api("/paper/reset", { method: "POST", body: v }), ["account", "trades", "equity", "risk"], () => setAsk(false));
  return (
    <Panel title="Cuenta simulada">
      <div className="space-y-4">
        <Field label="Capital inicial" hint="Mínimo 100">{(id) => <input id={id} className="field" inputMode="decimal" value={capital} onChange={(e) => setCapital(e.target.value)} />}</Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Comisión por operación (%)" hint="0,80 es la tarifa taker base de Kraken Pro en diciembre de 2026">{(id) => <input id={id} className="field" inputMode="decimal" value={fee} onChange={(e) => setFee(e.target.value)} />}</Field>
          <Field label="Deslizamiento (puntos básicos)" hint="Se suma al spread real del libro">{(id) => <input id={id} className="field" inputMode="decimal" value={slip} onChange={(e) => setSlip(e.target.value)} />}</Field>
        </div>
        {a.positions.length > 0 && <Notice>{a.positions.length === 1 ? "Cierra la posición abierta" : `Cierra las ${a.positions.length} posiciones abiertas`} antes de reiniciar.</Notice>}
        <Button disabled={bad || a.positions.length > 0} onClick={() => setAsk(true)}>Reiniciar cuenta con estos valores</Button>
        <Confirm open={ask} title="Reiniciar la cuenta simulada" action="Reiniciar cuenta" busy={reset.isPending} error={reset.error?.message} onConfirm={() => reset.mutate(undefined)} onClose={() => setAsk(false)}>
          <p>El capital vuelve a {num(v.initial_capital, 0)} y las estadísticas empiezan de cero. Las operaciones anteriores dejan de verse en la aplicación, pero siguen en la base de datos.</p>
        </Confirm>
      </div>
    </Panel>
  );
}

function Password() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useAction(() => api("/auth/password", { method: "POST", body: { current, new: next } }), [], () => { setCurrent(""); setNext(""); });
  return (
    <Panel title="Contraseña">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); change.mutate(undefined); }}>
        <Field label="Contraseña actual">{(id) => <input id={id} type="password" className="field" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />}</Field>
        <Field label="Contraseña nueva" hint="12 caracteres como mínimo. Cierra las demás sesiones.">{(id) => <input id={id} type="password" className="field" autoComplete="new-password" minLength={12} required value={next} onChange={(e) => setNext(e.target.value)} />}</Field>
        {change.error && <Notice kind="error">{change.error.message}</Notice>}
        {change.isSuccess && <Notice>Contraseña cambiada.</Notice>}
        <Button type="submit" busy={change.isPending}>Cambiar contraseña</Button>
      </form>
    </Panel>
  );
}

const ACTIONS: Record<string, string> = {
  "auth.setup": "Cuenta creada", "auth.login": "Inicio de sesión", "auth.login_failed": "Inicio de sesión fallido", "auth.password_changed": "Contraseña cambiada",
  "auth.code_failed": "Código de verificación incorrecto", "auth.two_steps_on": "Dos pasos activados", "auth.two_steps_off": "Dos pasos desactivados",
  "telegram.connected": "Telegram conectado", "telegram.disconnected": "Telegram desconectado", "backup.created": "Copia de seguridad guardada", "backup.downloaded": "Copia de seguridad descargada", "risk.mode_changed": "Modo de trabajo cambiado", "bot.saved": "Ajustes del bot guardados",
  "paper.order_filled": "Compra simulada ejecutada", "paper.order_rejected": "Orden rechazada", "paper.position_closed": "Posición cerrada", "paper.position_modified": "Salidas modificadas",
  "paper.account_reset": "Cuenta reiniciada", "risk.settings_changed": "Límites de riesgo cambiados", "risk.emergency_stop": "Parada de emergencia", "risk.emergency_released": "Operativa reanudada",
  "risk.breaker_tripped": "Circuit breaker activado", "risk.breaker_expired": "Circuit breaker levantado", "risk.breaker_rearmed": "Circuit breaker rearmado",
};

function Audit() {
  const audit = useQuery({ queryKey: ["audit"], queryFn: () => api<{ id: number; action: string; detail: Record<string, unknown>; created_at: string }[]>("/audit") });
  return (
    <Panel title="Registro de auditoría" flush>
      <Result of={audit}>
        {(rows) => (
          <ul className="max-h-96 overflow-y-auto">
            {rows.map((r) => (
              <li key={r.id} className="border-b border-line/60 px-4 py-2 text-sm last:border-b-0">
                <span className="font-medium">{ACTIONS[r.action] ?? r.action}</span>
                {typeof r.detail.symbol === "string" && <span className="ml-2">{r.detail.symbol}</span>}
                <span className="ml-2 text-xs text-faint">{fullDateTime(r.created_at)}</span>
                {typeof r.detail.reason === "string" && <p className="text-xs text-soft">{ { manual: "Cierre manual", stop_loss: "Stop-loss", trailing_stop: "Trailing stop", take_profit: "Take-profit", emergency: "Parada de emergencia", strategy: "Regla de la estrategia", bot: "Decisión del bot", bot_stop: "Bot detenido a mano", bot_trim: "Pesaba demasiado" }[r.detail.reason] ?? r.detail.reason}</p>}
              </li>
            ))}
          </ul>
        )}
      </Result>
    </Panel>
  );
}

export default function SettingsPage() {
  const account = useAccount();
  return (
    <Page title="Ajustes">
      <div className="gap-4 *:mb-4 *:break-inside-avoid lg:columns-2">
        <Telegram />
        <Mobile />
        <Backups />
        <TwoSteps />
        <Connections />
        <Result of={account}>{(a) => <PaperReset key={a.started_at} a={a} />}</Result>
        <Audit />
        <Password />
      </div>
    </Page>
  );
}
