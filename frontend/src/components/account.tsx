"use client";

import { useState } from "react";
import { AssetName } from "./asset-logo";
import { api, useAction } from "@/lib/api";
import { dateTime, editable, money, parseDecimal, pct, price, providerName, qty, tone } from "@/lib/format";
import type { Account, Position } from "@/lib/types";
import { Button, Confirm, cx, Empty, Field, Notice, Stat } from "./ui";

export function AccountStats({ a, className }: { a: Account; className?: string }) {
  return (
    <div className={cx("grid grid-cols-2 gap-x-6 gap-y-4", className)}>
      <Stat label="Capital total" value={money(a.equity)} sub={<span className={tone(a.total_pnl)}>{money(a.total_pnl, true)} ({pct(a.total_pnl_pct, true)})</span>} />
      <Stat label="Disponible" value={money(a.cash)} sub={`de ${money(a.initial_capital)} iniciales`} />
      <Stat label="Invertido" value={money(a.invested)} sub={`${pct(a.exposure_pct, false, 1)} de tu capital`} />
      <Stat label="Resultado de hoy (UTC)" value={<span className={tone(a.day_pnl)}>{money(a.day_pnl, true)}</span>} sub={`${pct(a.drawdown_pct)} por debajo de tu máximo`} />
    </div>
  );
}

function EditDialog({ p, onClose }: { p: Position; onClose: () => void }) {
  const [stop, setStop] = useState(editable(p.stop_loss));
  const [target, setTarget] = useState(p.take_profit ? editable(p.take_profit) : "");
  const [trail, setTrail] = useState(p.trailing_pct ? editable(p.trailing_pct) : "");
  const s = parseDecimal(stop);
  const invalid = s === null || (target !== "" && parseDecimal(target) === null) || (trail !== "" && parseDecimal(trail) === null);
  const save = useAction(
    () => {
      const body: Record<string, number | null> = { take_profit: target ? parseDecimal(target) : null, trailing_pct: trail ? parseDecimal(trail) : null };
      if (stop !== editable(p.stop_loss)) body.stop_loss = s;
      return api(`/paper/positions/${p.id}`, { method: "PATCH", body });
    },
    ["account"],
    onClose,
  );
  return (
    <Confirm
      open title={`Salidas de ${p.symbol}`} action="Guardar salidas" variant="primary" busy={save.isPending} onClose={onClose}
      onConfirm={() => !invalid && save.mutate(undefined)} error={save.error?.message ?? (invalid ? "Usa números positivos sin separador de miles." : null)}
    >
      <Field label="Stop-loss" hint="Solo se puede subir: bajarlo aumentaría el riesgo aprobado.">
        {(id) => <input id={id} className="field" inputMode="decimal" value={stop} onChange={(e) => setStop(e.target.value)} />}
      </Field>
      <Field label="Take-profit" hint="Vacío para no usarlo">
        {(id) => <input id={id} className="field" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} />}
      </Field>
      <Field label="Trailing stop (%)" hint="Empieza a seguir al precio cuando la posición está en beneficio">
        {(id) => <input id={id} className="field" inputMode="decimal" value={trail} onChange={(e) => setTrail(e.target.value)} />}
      </Field>
    </Confirm>
  );
}

export function Positions({ positions, compact }: { positions: Position[]; compact?: boolean }) {
  const [closing, setClosing] = useState<Position | null>(null);
  const [editing, setEditing] = useState<Position | null>(null);
  const close = useAction((p: Position) => api(`/paper/positions/${p.id}/close`, { method: "POST" }), ["account", "trades", "equity", "risk"], () => setClosing(null));
  if (!positions.length) return <Empty>No tienes nada comprado.</Empty>;
  return (
    <>
      <div className="overflow-x-auto">
        <table className="grid-table">
          <thead>
            <tr>
              <th>Activo</th>
              {!compact && <th className="num">Cantidad</th>}
              <th className="num">Entrada</th>
              <th className="num">Actual</th>
              <th className="num">Resultado</th>
              {!compact && <th className="num">Stop</th>}
              {!compact && <th className="num">Objetivo</th>}
              {!compact && <th>Abierta</th>}
              {!compact && <th />}
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr key={p.id}>
                <td>
                  <AssetName symbol={p.symbol} />
                  {!compact && p.strategy && <span className="ml-2 text-xs text-info">{p.strategy}</span>}
                  {!compact && <span className="ml-2 text-xs text-faint">{p.simulated_data ? "datos simulados" : `${providerName(p.provider)}, ${p.market}`}</span>}
                </td>
                {!compact && <td className="num">{qty(p.qty)}</td>}
                <td className="num">{price(p.entry_price)}</td>
                <td className="num">
                  {price(p.mark)}
                  {!p.mark_fresh && <span className="ml-1 text-xs text-caution">antiguo</span>}
                </td>
                <td className={cx("num", tone(p.pnl))}>
                  {money(p.pnl, true)} <span className="text-xs">({pct(p.pnl_pct, true)})</span>
                </td>
                {!compact && <td className="num">{price(p.stop_loss)}{p.trailing_pct && <span className="ml-1 text-xs text-faint">trailing {pct(p.trailing_pct, false, 1)}</span>}</td>}
                {!compact && <td className="num">{price(p.take_profit)}</td>}
                {!compact && <td className="text-soft">{dateTime(p.opened_at)}</td>}
                {!compact && (
                  <td className="num">
                    <span className="inline-flex gap-1.5">
                      <Button small onClick={() => setEditing(p)}>Editar salidas</Button>
                      <Button small onClick={() => setClosing(p)}>Cerrar</Button>
                    </span>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <EditDialog key={editing.id} p={editing} onClose={() => setEditing(null)} />}
      <Confirm
        open={closing !== null} title={`Cerrar ${closing?.symbol ?? ""}`} action="Cerrar posición" busy={close.isPending} error={close.error?.message}
        onClose={() => { setClosing(null); close.reset(); }} onConfirm={() => closing && close.mutate(closing)}
      >
        <p>Se venderá toda la posición simulada al precio actual del libro de órdenes, con comisión y deslizamiento.</p>
      </Confirm>
      {compact && positions.some((p) => !p.mark_fresh) && <div className="p-2"><Notice kind="warning">Alguna posición no tiene precio reciente.</Notice></div>}
    </>
  );
}
