"use client";

import { Check, X } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { Button, cx, Loading, Notice, Page, Panel } from "@/components/ui";
import { api, useAccount, useAction, useBackups, useMe, useRisk, useStatus, useTrades } from "@/lib/api";
import { money, num } from "@/lib/format";

const DAYS = 90, TRADES = 30;

const MODES = [
  { id: "analysis", name: "Solo análisis", text: "Ves precios, señales y avisos. No se compra nada, ni tú ni el bot. Lo que ya está comprado conserva sus salidas." },
  { id: "paper", name: "Práctica", text: "Se compra y se vende con dinero ficticio y precios reales." },
] as const;

function Modes() {
  const risk = useRisk();
  const set = useAction((mode: string) => api("/risk/mode", { method: "PUT", body: { mode } }), ["risk", "status", "preview"]);
  if (!risk.data) return <Loading />;
  const current = risk.data.mode;
  return (
    <Panel title="Modo de trabajo">
      <ul className="space-y-3">
        {MODES.map((m) => (
          <li key={m.id} className={cx("flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4", m.id === current ? "border-brand" : "border-line")}>
            <div className="min-w-0 flex-1 basis-64"><p className="font-semibold">{m.name}</p><p className="mt-0.5 text-sm text-soft">{m.text}</p></div>
            {m.id === current ? <span className="text-sm font-semibold text-brand">En uso</span> : <Button busy={set.isPending} onClick={() => set.mutate(m.id)}>Usar este modo</Button>}
          </li>
        ))}
        <li className="rounded-xl border border-dashed border-line p-4">
          <p className="font-semibold text-soft">Dinero real <span className="ml-1 text-xs font-medium text-caution">No disponible</span></p>
          <p className="mt-0.5 text-sm text-soft">La conexión con Kraken se está construyendo y solo se ha probado contra un Kraken de mentira. La aplicación no la usa ni te pide claves, así que nada de lo que pulses aquí mueve dinero de verdad.</p>
        </li>
      </ul>
      {set.error && <div className="mt-3"><Notice kind="error">{set.error.message}</Notice></div>}
    </Panel>
  );
}

function Readiness() {
  const account = useAccount(), trades = useTrades(), me = useMe(), backups = useBackups(), status = useStatus(), risk = useRisk();
  if (!account.data || !trades.data || !me.data || !backups.data || !status.data || !risk.data) return <Loading label="Comprobando" />;
  const s = trades.data.stats;
  const days = Math.floor((Date.now() - new Date(account.data.started_at).getTime()) / 86_400_000);
  const limit = risk.data.settings.max_drawdown_pct;
  const last = backups.data.items[0];
  const rows: { ok: boolean; text: string; now: ReactNode }[] = [
    { ok: days >= DAYS, text: `Practicar al menos ${DAYS} días con la misma cuenta`, now: `Llevas ${days}.` },
    { ok: s.trades >= TRADES, text: `Cerrar ${TRADES} operaciones o más`, now: `Llevas ${s.trades}. Con menos, el resultado puede ser suerte.` },
    { ok: s.trades >= TRADES && s.net_pnl > 0, text: "Ganar después de comisiones", now: s.trades ? <>Tus operaciones cerradas suman {money(s.net_pnl, true)}. <Link href="/history" className="text-info hover:underline">Ver historial</Link></> : "Aún no has cerrado ninguna." },
    { ok: s.trades > 0 && (s.max_drawdown ?? 0) < limit, text: `No haber bajado nunca un ${num(limit, 0)} % desde tu máximo`, now: `Tu peor bajada ha sido del ${num(s.max_drawdown ?? 0, 1)} %.` },
    { ok: me.data.two_steps, text: "Tener la verificación en dos pasos", now: me.data.two_steps ? "Activada." : <Link href="/settings" className="text-info hover:underline">Activarla en Ajustes</Link> },
    { ok: status.data.telegram_configured, text: "Recibir avisos en el móvil", now: status.data.telegram_configured ? "Telegram conectado." : <Link href="/settings" className="text-info hover:underline">Conectar Telegram en Ajustes</Link> },
    { ok: !backups.data.supported || (!!last && Date.now() - new Date(last.created_at).getTime() < 2 * 86_400_000), text: "Tener una copia de seguridad reciente", now: !backups.data.supported ? "Se hace fuera de la aplicación." : last ? `Hay ${backups.data.items.length}.` : "Aún no hay ninguna." },
  ];
  const done = rows.filter((r) => r.ok).length;
  return (
    <Panel title="Antes de pensar en dinero real" aside={`${done} de ${rows.length}`}>
      <ul className="space-y-3 text-sm">
        {rows.map((r) => (
          <li key={r.text} className="flex items-start gap-2.5">
            {r.ok ? <Check className="mt-0.5 size-4 shrink-0 text-up" aria-label="Cumplido" /> : <X className="mt-0.5 size-4 shrink-0 text-faint" aria-label="Pendiente" />}
            <div><p className={r.ok ? "" : "font-medium"}>{r.text}</p><p className="text-soft">{r.now}</p></div>
          </li>
        ))}
      </ul>
      <p className="mt-4 border-t border-line pt-3 text-xs text-faint">Cumplirlo todo no activa nada ni asegura que vayas a ganar. Es lo mínimo para plantearlo con calma.</p>
    </Panel>
  );
}

export default function LiveTradingPage() {
  return (
    <Page title="Trading real" intro="Elige cómo trabaja la aplicación y mira qué te falta antes de plantearte usar dinero de verdad.">
      <div className="grid items-start gap-5 lg:grid-cols-2"><Modes /><Readiness /></div>
    </Page>
  );
}
