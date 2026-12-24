"use client";

import { ChevronDown, Plus, Search, X } from "lucide-react";
import dynamic from "next/dynamic";
import { useDeferredValue, useState } from "react";
import { api, useAction, useMarkets, usePlanCurve, usePlanIdeas } from "@/lib/api";
import { base, day, label, money, num, parseDecimal, pct, price, shortDateTime, tone } from "@/lib/format";
import { evenly, type Part, total } from "@/lib/plans";
import type { Plan, PlanPreview } from "@/lib/types";
import { AssetLogo } from "./asset-logo";
import { Button, Confirm, cx, Empty, Field, Loading, Notice, Panel, Result, Stat } from "./ui";

const EquityChart = dynamic(() => import("./chart").then((m) => m.EquityChart), { ssr: false, loading: () => <Loading /> });
const MAX = 15;
const newKey = () => `plan-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

function Curve({ plan }: { plan: Plan }) {
  const curve = usePlanCurve(plan.id);
  return <Result of={curve}>{(points) => (points.length > 1 ? <EquityChart points={points} initial={plan.amount} /> : <Empty>La línea empieza a dibujarse en unos minutos.</Empty>)}</Result>;
}

export function PlanCard({ plan }: { plan: Plan }) {
  const [open, setOpen] = useState(false);
  const [selling, setSelling] = useState(false);
  const sell = useAction(() => api(`/plans/${plan.id}/sell`, { method: "POST" }), ["plans", "plan-curve"], () => setSelling(false));
  return (
    <Panel title={plan.name} aside={plan.closed_at ? `Vendido el ${shortDateTime(plan.closed_at)}` : `Desde el ${shortDateTime(plan.created_at)}`}>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <Stat label="Invertiste" value={money(plan.amount)} sub="USD ficticios" />
        <Stat label={plan.closed_at ? "Te quedó" : "Ahora vale"} value={money(plan.value)} />
        <Stat label="Resultado" value={<span className={tone(plan.pnl)}>{money(plan.pnl, true)}</span>} sub={pct(plan.pnl_pct, true)} />
      </div>
      {!plan.reliable && <p className="mt-3 text-sm text-caution">Falta algún precio reciente. Se muestra el último conocido.</p>}
      <ul className="mt-4 divide-y divide-line border-y border-line text-sm">
        {plan.items.map((i) => (
          <li key={i.symbol} className="figures flex items-center gap-3 py-2.5">
            <AssetLogo symbol={i.symbol} size={24} />
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{i.name ?? base(i.symbol)}</span>
              <span className="block text-xs text-faint">{num(i.share, 0)} % del plan, a {price(i.price)}</span>
            </span>
            <span className="text-right">
              <span className="block">{money(i.value)}</span>
              <span className={cx("block text-xs", tone(i.pnl))}>{pct(i.pnl_pct, true)}</span>
            </span>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button aria-expanded={open} onClick={() => setOpen(!open)}><ChevronDown className={cx("size-4 transition-transform", open && "rotate-180")} aria-hidden /> {open ? "Ocultar evolución" : "Ver evolución"}</Button>
        {!plan.closed_at && <Button variant="quiet" onClick={() => { sell.reset(); setSelling(true); }}>Vender todo</Button>}
      </div>
      {open && <div className="-mx-4 mt-3 lg:-mx-5"><Curve plan={plan} /></div>}
      <Confirm open={selling} title={`¿Vender «${plan.name}»?`} action="Vender todo" busy={sell.isPending} error={sell.error?.message} onConfirm={() => sell.mutate(undefined)} onClose={() => setSelling(false)}>
        <p>Se venderá todo al precio de ahora, con dinero ficticio. El plan quedará abajo, con su resultado final.</p>
      </Confirm>
    </Panel>
  );
}

function AddAsset({ taken, onAdd }: { taken: string[]; onAdd: (symbol: string, name: string | null) => void }) {
  const [search, setSearch] = useState("");
  const text = useDeferredValue(search.trim());
  const found = useMarkets(text, "stock", "", text.length > 1);
  return (
    <div>
      <label className="relative block">
        <span className="sr-only">Buscar para añadir</span>
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2" aria-hidden />
        <input className="field pl-9!" placeholder="Añadir: SpaceX, Nvidia, oro, Bitcoin…" value={search} onChange={(e) => setSearch(e.target.value)} />
      </label>
      {text.length > 1 && (
        <Result of={found}>
          {(d) => {
            const rows = d.rows.filter((r) => !taken.includes(r.symbol)).slice(0, 8);
            return rows.length ? (
              <ul className="mt-2 divide-y divide-line rounded-sm border border-line">
                {rows.map((r) => (
                  <li key={r.symbol}>
                    <button type="button" className="flex min-h-11 w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-raised" onClick={() => { onAdd(r.symbol, r.name); setSearch(""); }}>
                      <AssetLogo symbol={r.symbol} />
                      <span className="min-w-0 flex-1 truncate">{r.name ?? label(r.symbol)} {!r.open && <span className="text-xs text-caution">bolsa cerrada</span>}</span>
                      <span className="figures text-soft">{price(r.mark)}</span>
                      <Plus className="size-4 text-brand" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 text-sm text-soft">Kraken no ofrece ahora nada más que coincida con «{text}».</p>;
          }}
        </Result>
      )}
    </div>
  );
}

function Outcome({ p, amount }: { p: PlanPreview; amount: number }) {
  const problems = p.items.filter((i) => i.error || !i.open);
  const names = (symbols: string[]) => symbols.map((s) => p.items.find((i) => i.symbol === s)?.name ?? base(s)).join(", ");
  return (
    <div className="space-y-4">
      {problems.map((i) => <Notice key={i.symbol} kind="warning">{i.error ?? `${i.name ?? base(i.symbol)}: la bolsa está cerrada ahora. Podrás invertir cuando abra, o quitarlo del plan.`}</Notice>)}
      {p.entry_cost !== null && <p className="text-sm text-soft">Comprar cuesta unos <strong className="font-semibold text-ink">{money(p.entry_cost)}</strong> entre comisiones y diferencia de precios. El plan empezará perdiendo eso.</p>}
      {p.past.ok ? (
        <div>
          <h3 className="font-semibold">Si lo hubieras hecho el {day(p.past.since)}</h3>
          <div className="mt-3 grid grid-cols-2 gap-4">
            <Stat label={`${money(amount)} serían`} value={money(p.past.final)} sub={<span className={tone(p.past.change_pct)}>{pct(p.past.change_pct, true, 1)}</span>} />
            <Stat label="Peor bajada" value={<span className={tone(p.past.worst_drop_pct)}>{pct(p.past.worst_drop_pct, true, 1)}</span>} sub="desde su mejor momento" />
          </div>
          <div className="-mx-4 lg:-mx-5"><EquityChart points={p.past.curve} initial={amount} /></div>
          <p className="text-sm text-soft">
            {p.past.limited_by && `No hay precios anteriores de ${names([p.past.limited_by])}. `}
            Es el pasado de un reparto elegido hoy, sabiendo ya cómo les ha ido: no dice lo que pasará.
          </p>
        </div>
      ) : (
        <p className="text-sm text-soft">{p.past.skipped.length ? `No se puede enseñar el pasado: el histórico de ${names(p.past.skipped)} es muy corto o tiene fallos.` : "No hay histórico suficiente para enseñar el pasado."}</p>
      )}
    </div>
  );
}

export function NewPlan({ onDone }: { onDone?: () => void }) {
  const ideas = usePlanIdeas();
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("1000");
  const [parts, setParts] = useState<Part[]>([]);
  const [names, setNames] = useState<Record<string, string | null>>({});
  const [key, setKey] = useState(newKey);
  const sum = total(parts);
  const cash = parseDecimal(amount);
  const ready = parts.length > 0 && sum === 100 && cash !== null && cash >= 20 && cash <= 1_000_000;
  const body = { amount: cash, items: parts.map((p) => ({ symbol: p.symbol, weight: parseDecimal(p.weight) })) };
  const shape = JSON.stringify(body);
  const preview = useAction((b: string) => api<PlanPreview>("/plans/preview", { method: "POST", body: JSON.parse(b) }), []);
  const create = useAction(
    () => api("/plans", { method: "POST", body: { ...body, key, name: name.trim() || "Mi plan" } }),
    ["plans"],
    () => { setParts([]); setName(""); setKey(newKey()); preview.reset(); onDone?.(); },
  );
  const shown = preview.data && preview.variables === shape ? preview.data : null;
  const nameOf = (s: string) => names[s] ?? shown?.items.find((i) => i.symbol === s)?.name ?? base(s);
  return (
    <Panel title="Crear un plan">
      <div className="space-y-5">
        {!!ideas.data?.length && (
          <div>
            <p className="text-sm text-soft">Empieza con un ejemplo, y cámbialo si quieres. No son consejos de inversión.</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {ideas.data.map((i) => (
                <button key={i.key} type="button" className="rounded-xl border border-line p-3 text-left text-sm hover:bg-raised" onClick={() => { setName(i.name); setNames((o) => ({ ...o, ...Object.fromEntries(i.items.map((x) => [x.symbol, x.name])) })); setParts(i.items.map((x) => ({ symbol: x.symbol, weight: String(x.weight) }))); }}>
                  <span className="block font-semibold">{i.name}</span>
                  <span className="mt-0.5 block text-soft">{i.about}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        <AddAsset taken={parts.map((p) => p.symbol)} onAdd={(s, n) => { if (parts.length < MAX) { setNames((o) => ({ ...o, [s]: n })); setParts(evenly([...parts.map((p) => p.symbol), s])); } }} />
        {parts.length >= MAX && <p className="text-sm text-soft">Un plan admite hasta {MAX} activos.</p>}
        {parts.length > 0 && (
          <>
            <ul className="divide-y divide-line border-y border-line text-sm">
              {parts.map((p) => (
                <li key={p.symbol} className="flex items-center gap-3 py-2">
                  <AssetLogo symbol={p.symbol} size={24} />
                  <span className="min-w-0 flex-1 truncate font-medium">{nameOf(p.symbol)}</span>
                  <span className="flex items-center gap-1.5">
                    <input className="field w-16! text-right" inputMode="decimal" aria-label={`Porcentaje para ${nameOf(p.symbol)}`} value={p.weight} onChange={(e) => setParts(parts.map((x) => (x.symbol === p.symbol ? { ...x, weight: e.target.value } : x)))} />%
                  </span>
                  <Button small variant="quiet" aria-label={`Quitar ${nameOf(p.symbol)}`} onClick={() => setParts(parts.filter((x) => x.symbol !== p.symbol))}><X className="size-4" aria-hidden /></Button>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className={sum === 100 ? "text-soft" : "text-caution"}>{sum === null ? "Escribe un porcentaje en cada uno." : sum === 100 ? "Suma 100 %." : `Suma ${num(sum, sum % 1 ? 2 : 0)} %. Tiene que sumar 100 %.`}</span>
              <Button small onClick={() => setParts(evenly(parts.map((p) => p.symbol)))}>Repartir igual</Button>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Cuánto inviertes (USD ficticios)" error={cash === null || cash < 20 || cash > 1_000_000 ? "Entre 20 y 1.000.000." : null}>{(id) => <input id={id} className="field" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />}</Field>
              <Field label="Nombre del plan">{(id) => <input id={id} className="field" maxLength={60} placeholder="Mi plan" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
            </div>
            {preview.error && <Notice kind="error">{preview.error.message}</Notice>}
            {shown && <Outcome p={shown} amount={cash!} />}
            {create.error && <Notice kind="error">{create.error.message}</Notice>}
            <div className="flex flex-wrap gap-2">
              {!shown && <Button variant="primary" disabled={!ready} busy={preview.isPending} onClick={() => preview.mutate(shape)}>Ver cómo quedaría</Button>}
              {shown && <Button variant="buy" disabled={!ready || !shown.ok} busy={create.isPending} onClick={() => create.mutate(undefined)}>Invertir en simulación</Button>}
            </div>
          </>
        )}
      </div>
    </Panel>
  );
}
