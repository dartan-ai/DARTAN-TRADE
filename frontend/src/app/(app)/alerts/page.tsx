"use client";

import { Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { SymbolSelect } from "@/components/market";
import { SignalGuide } from "@/components/reading";
import { DesktopNotices } from "@/components/settings/desktop";
import { Button, Confirm, cx, Empty, Field, Notice, Page, Panel, Result, Toggle } from "@/components/ui";
import { api, useAction, useEvents, useKinds, useRules, useStatus } from "@/lib/api";
import { dateTime, editable, fullDateTime, num, parseAmount, parseDecimal, price } from "@/lib/format";
import { useSelection } from "@/lib/selection";
import type { AlertRule, Timeframe } from "@/lib/types";
import { TIMEFRAMES } from "@/lib/types";

const TELEGRAM: Record<string, string> = { sent: "Enviada a Telegram", failed: "Telegram falló", not_configured: "Telegram sin configurar", pending: "Enviando a Telegram" };

function NewRule() {
  const kinds = useKinds();
  const status = useStatus();
  const sel = useSelection();
  const [kind, setKind] = useState("price_above");
  const [symbol, setSymbol] = useState<string | null>(null);
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");
  const [value, setValue] = useState("");
  const [telegram, setTelegram] = useState(false);
  const k = kinds.data?.find((x) => x.kind === kind);
  const needsSymbol = k?.threshold ?? true;
  const hasSymbol = !["loss_limit", "disconnect", "strong_move"].includes(kind);
  const asset = symbol ?? (needsSymbol ? sel.symbol : "");
  const threshold = parseDecimal(value);
  const rsi = kind.startsWith("rsi_");
  const bad = needsSymbol && (threshold === null || (rsi && threshold >= 100));
  const create = useAction(
    () => api("/alerts/rules", { method: "POST", body: { kind, symbol: (hasSymbol && asset) || null, timeframe: k?.scope === "candle" ? timeframe : null, threshold: k?.threshold ? threshold : null, telegram } }),
    ["rules"],
    () => setValue(""),
  );
  return (
    <Panel title="Nueva alerta">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!bad) create.mutate(undefined); }}>
        <Field label="Avisar cuando ocurra" hint={k?.help}>
          {(id) => (
            <select id={id} className="field" value={kind} onChange={(e) => { setKind(e.target.value); setSymbol(null); create.reset(); }}>
              {(kinds.data ?? []).map((x) => <option key={x.kind} value={x.kind}>{x.label}</option>)}
            </select>
          )}
        </Field>
        {hasSymbol && <Field label="Activo">{(id) => <SymbolSelect id={id} value={asset} onChange={setSymbol} optional={needsSymbol ? undefined : k?.scope === "system" ? "Todos" : "Toda mi lista"} />}</Field>}
        {k?.scope === "candle" && (
          <Field label="Gráfico" hint="Cada cuánto se mira el precio. En el de 1h se comprueba una vez por hora.">
            {(id) => <select id={id} className="field" value={timeframe} onChange={(e) => setTimeframe(e.target.value as Timeframe)}>{TIMEFRAMES.map((t) => <option key={t}>{t}</option>)}</select>}
          </Field>
        )}
        {k?.threshold && (
          <Field label={rsi ? "Valor del RSI" : "Precio"} error={value && bad ? "Usa un número positivo sin separador de miles" + (rsi ? ", menor que 100" : "") : null}>
            {(id) => <input id={id} className="field" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />}
          </Field>
        )}
        <div className="flex items-center justify-between text-sm">
          <span>Enviar también a Telegram</span>
          <Toggle label="Enviar a Telegram" checked={telegram} onChange={setTelegram} disabled={!status.data?.telegram_configured} />
        </div>
        {create.error && <Notice kind="error">{create.error.message}</Notice>}
        <Button type="submit" variant="primary" busy={create.isPending} disabled={bad}>Crear alerta</Button>
      </form>
    </Panel>
  );
}

function EditRule({ r, onClose }: { r: AlertRule; onClose: () => void }) {
  const rsi = r.kind.startsWith("rsi_");
  const [value, setValue] = useState(editable(r.threshold ?? 0));
  const [wait, setWait] = useState(String(r.cooldown_minutes));
  const v = parseDecimal(value), w = parseAmount(wait);
  const bad = v === null || (rsi && v >= 100) || w === null || !Number.isInteger(w) || w > 10080;
  const save = useAction(() => api(`/alerts/rules/${r.id}`, { method: "PATCH", body: { threshold: v, cooldown_minutes: w } }), ["rules"], onClose);
  return (
    <Confirm open title={`${r.label} (${r.symbol})`} action="Guardar" variant="primary" busy={save.isPending} onClose={onClose} onConfirm={() => !bad && save.mutate(undefined)} error={save.error?.message ?? (bad ? "Revisa los valores: números positivos sin separador de miles." : null)}>
      <Field label={rsi ? "Valor del RSI" : "Precio"}>{(id) => <input id={id} className="field" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />}</Field>
      <Field label="Minutos sin repetir el aviso" hint="Si el precio cruza varias veces seguidas, solo avisa una vez en ese tiempo.">{(id) => <input id={id} className="field" inputMode="numeric" value={wait} onChange={(e) => setWait(e.target.value)} />}</Field>
    </Confirm>
  );
}

function describe(r: AlertRule) {
  const parts = [r.symbol ?? (r.scope === "candle" ? "Toda mi lista" : "Toda la cuenta")];
  if (r.scope === "candle") parts.push(r.timeframe ?? "todos los gráficos vigilados");
  return parts.join(", ");
}

export default function AlertsPage() {
  const rules = useRules();
  const events = useEvents();
  const status = useStatus();
  const patch = useAction(({ id, ...body }: { id: number; enabled?: boolean; telegram?: boolean }) => api(`/alerts/rules/${id}`, { method: "PATCH", body }), ["rules"]);
  const remove = useAction((id: number) => api(`/alerts/rules/${id}`, { method: "DELETE" }), ["rules"]);
  const read = useAction(() => api("/alerts/events/read", { method: "POST" }), ["events"]);
  const [editing, setEditing] = useState<AlertRule | null>(null);
  const error = patch.error ?? remove.error;
  return (
    <Page title="Avisos" intro="Elige qué quieres vigilar y la aplicación te avisa cuando ocurre. Un aviso cuenta lo que ha pasado, no lo que va a pasar.">
      <SignalGuide />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <div className="flex min-w-0 flex-col gap-5">
          {error && <Notice kind="error">{error.message}</Notice>}
          <Panel title="Mis alertas" flush>
            <Result of={rules}>
              {(rows) => rows.length ? (
                <div className="overflow-x-auto">
                  <table className="grid-table">
                    <thead><tr><th>Alerta</th><th>Se aplica a</th><th>Último aviso</th><th>Telegram</th><th>Activa</th><th /></tr></thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.id} className={cx(!r.enabled && "text-faint")}>
                          <td className="min-w-48 whitespace-normal! font-medium">{r.label} {r.threshold !== null && (r.kind.startsWith("rsi") ? num(r.threshold, 0) : price(r.threshold))}</td>
                          <td className="min-w-32 whitespace-normal!">{describe(r)}</td>
                          <td className="text-soft">{r.last_fired_at ? dateTime(r.last_fired_at) : "Nunca"}</td>
                          <td><Toggle label={`Telegram para ${r.label}`} checked={r.telegram} disabled={!status.data?.telegram_configured && !r.telegram} onChange={(v) => patch.mutate({ id: r.id, telegram: v })} /></td>
                          <td><Toggle label={`Activar ${r.label}`} checked={r.enabled} onChange={(v) => patch.mutate({ id: r.id, enabled: v })} /></td>
                          <td className="num">{r.threshold !== null && <Button small variant="quiet" aria-label={`Cambiar alerta: ${r.label}, ${describe(r)}`} onClick={() => setEditing(r)}><Pencil className="size-3.5" aria-hidden /></Button>}<Button small variant="quiet" aria-label={`Eliminar alerta: ${r.label}, ${describe(r)}`} onClick={() => remove.mutate(r.id)}><Trash2 className="size-3.5" aria-hidden /></Button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <Empty>No tienes alertas. Crea la primera con el formulario.</Empty>}
            </Result>
          </Panel>
          {editing && <EditRule key={editing.id} r={editing} onClose={() => setEditing(null)} />}
          <Panel title="Lo que ha pasado" className="-order-1" flush aside={!!events.data?.unread && <Button small onClick={() => read.mutate(undefined)}>Marcar {events.data.unread} como leídos</Button>}>
            <Result of={events}>
              {(d) => d.events.length ? (
                <ul>
                  {d.events.map((e) => (
                    <li key={e.id} className="flex items-start gap-3 border-b border-line/60 px-4 py-3.5 text-sm last:border-b-0">
                      <span className={cx("mt-1.5 size-2 shrink-0 rounded-full", e.read ? "bg-line" : e.severity === "critical" ? "bg-down" : e.severity === "warning" ? "bg-caution" : "bg-info")}><span className="sr-only">{e.read ? "Leído" : "Sin leer"}</span></span>
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">{e.message}</p>
                        {e.detail && <p className="mt-1 max-w-[80ch] whitespace-pre-line text-soft">{e.detail}</p>}
                        <p className="mt-1 text-xs text-faint">{e.label}, {fullDateTime(e.created_at)}{e.telegram_status && `. ${TELEGRAM[e.telegram_status] ?? ""}`}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : <Empty>Todavía no ha saltado ninguna alerta.</Empty>}
            </Result>
          </Panel>
        </div>
        <div className="space-y-5"><NewRule /><Panel title="Dónde te llegan"><DesktopNotices />{status.data && <p className="mt-4 border-t border-line pt-4 text-sm">{status.data.telegram_configured ? "Telegram está conectado: elige en la tabla qué avisos te envía." : <>Para recibirlos en el móvil, <Link href="/settings" className="text-info hover:underline">conecta Telegram en Ajustes</Link>.</>}</p>}</Panel></div>
      </div>
    </Page>
  );
}
