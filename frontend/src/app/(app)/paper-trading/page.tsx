"use client";

import { useQuery } from "@tanstack/react-query";
import { Check as CheckIcon, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useDeferredValue, useEffect, useRef, useState } from "react";
import { AccountStats, Positions } from "@/components/account";
import { LivePrice, SymbolSelect, TokenNote } from "@/components/market";
import { Button, cx, Field, Loading, Notice, Page, Panel, Result } from "@/components/ui";
import { api, useAccount, useAction, useAnalysis, useStatus } from "@/lib/api";
import { editable, label, money, parseDecimal, pct, price, qty } from "@/lib/format";
import { useQuote } from "@/lib/live";
import { useSelection } from "@/lib/selection";
import type { Check, Position, Preview } from "@/lib/types";

const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");

function Checks({ checks }: { checks: Check[] }) {
  return (
    <ul className="space-y-1.5 text-xs">
      {[...checks].sort((a, b) => Number(a.ok) - Number(b.ok)).map((c) => (
        <li key={c.code} className="flex items-start gap-2">
          {c.ok ? <CheckIcon className="mt-0.5 size-3.5 shrink-0 text-up" aria-label="Cumple" /> : <X className="mt-0.5 size-3.5 shrink-0 text-down" aria-label="No cumple" />}
          <span className={c.ok ? "text-soft" : "text-ink"}>
            <strong className="font-medium">{c.label}.</strong> {c.detail}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Ticket() {
  const params = useSearchParams();
  const { symbol: chosen, setSymbol, timeframe } = useSelection();
  const given = params.get("symbol");
  const symbol = chosen;
  const [stop, setStop] = useState("");
  const [target, setTarget] = useState("");
  const [trail, setTrail] = useState("");
  const [amount, setAmount] = useState("");
  const [signal, setSignal] = useState<number | null>(null);
  const [done, setDone] = useState<Position | null>(null);
  const [orderId, setOrderId] = useState(newId);
  const analysis = useAnalysis(symbol, timeframe);
  const quote = useQuote(symbol);
  const atr = analysis.data?.state?.indicators.atr;
  const last = quote?.last ?? analysis.data?.state?.close;

  // Los niveles que llegan desde una señal se cargan una sola vez.
  const loaded = useRef(false);
  useEffect(() => {
    if (loaded.current || !given) return;
    loaded.current = true;
    setSymbol(given);
    const n = (k: string) => {
      const v = Number(params.get(k));
      return Number.isFinite(v) && v > 0 ? v : null;
    };
    const s = n("stop"), t = n("target");
    if (s) setStop(editable(s));
    if (t) setTarget(editable(t));
    setSignal(n("signal"));
  }, [given, params, setSymbol]);

  const pick = (s: string) => {
    setSymbol(s);
    setStop("");
    setTarget("");
    setSignal(null);
    setDone(null);
  };
  const s = parseDecimal(stop), t = parseDecimal(target), tr = parseDecimal(trail), q = parseDecimal(amount);
  const bad = (raw: string, v: number | null) => (raw !== "" && v === null ? "Usa un número positivo sin separador de miles" : null);
  const valid = symbol !== "" && s !== null && !bad(target, t) && !bad(trail, tr) && !bad(amount, q);
  const body = { symbol, stop_loss: s, take_profit: t, trailing_pct: tr, amount: q, signal_id: signal };
  // La consulta usa siempre un cuerpo completo: mientras se escribe, la clave queda en null.
  const key = useDeferredValue(valid ? JSON.stringify(body) : null);
  const preview = useQuery({
    queryKey: ["preview", key],
    enabled: key !== null,
    refetchInterval: 8000,
    placeholderData: (p) => p,
    retry: false,
    queryFn: () => api<Preview>("/paper/orders/preview", { method: "POST", body: { ...JSON.parse(key!), client_order_id: "vista-previa" } }),
  });
  const buy = useAction(
    () => api<Position>("/paper/orders", { method: "POST", body: { ...body, client_order_id: orderId } }),
    ["account", "risk", "equity", "preview"],
    (p) => {
      setDone(p);
      setOrderId(newId());
      for (const clear of [setStop, setTarget, setTrail, setAmount]) clear("");
      setSignal(null);
    },
  );
  const p = valid ? preview.data : undefined;

  return (
    <Panel title="Nueva compra simulada" aside={<span>Precio <LivePrice symbol={symbol} fallback={last} className="font-semibold text-ink" /></span>}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (valid && p?.ok) buy.mutate(undefined);
        }}
      >
        <Field label="Activo">{(id) => <SymbolSelect id={id} value={symbol} onChange={pick} />}</Field>
        <TokenNote symbol={symbol} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Límite de pérdida" error={bad(stop, s)} hint="Stop-loss. Si el precio baja hasta aquí, se vende solo. Obligatorio.">
            {(id) => <input id={id} className="field" inputMode="decimal" value={stop} onChange={(e) => { setStop(e.target.value); setDone(null); }} />}
          </Field>
          <Field label="Objetivo" error={bad(target, t)} hint="Take-profit. Si el precio sube hasta aquí, se vende solo. Opcional.">
            {(id) => <input id={id} className="field" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} />}
          </Field>
        </div>
        <Button
          small disabled={!atr || !last}
          onClick={() => {
            if (!atr || !last) return;
            setStop(editable(last - 2 * atr));
            setTarget(editable(last + 4 * atr));
          }}
          title={`Límite a 2 ATR y objetivo a 4 ATR del gráfico de ${timeframe}`}
        >
          Rellenar los dos precios por mí
        </Button>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Dinero que quieres gastar" error={bad(amount, q)} hint="Con la comisión incluida. Vacío, se calcula según tus límites de riesgo.">
            {(id) => <input id={id} className="field" inputMode="decimal" placeholder="Automático" value={amount} onChange={(e) => setAmount(e.target.value)} />}
          </Field>
          <Field label="Límite que sube (%)" error={bad(trail, tr)} hint="Trailing stop. Sigue al precio cuando sube. Opcional.">
            {(id) => <input id={id} className="field" inputMode="decimal" value={trail} onChange={(e) => setTrail(e.target.value)} />}
          </Field>
        </div>
        {!valid && <p className="text-sm text-soft">Escribe un límite de pérdida, o pulsa «Rellenar los dos precios por mí», para ver cuánto comprarías y cuánto podrías perder.</p>}
        {valid && preview.error && <Notice kind="error">{preview.error.message}</Notice>}
        {valid && preview.isPending && <Loading label="Consultando el libro de órdenes" />}
        {p && (
          <div className={cx("space-y-3 rounded-sm border border-line bg-ground p-3", preview.isPlaceholderData && "opacity-60")}>
            {p.error && <Notice kind="error">{p.error}</Notice>}
            {p.fill && (
              <dl className="figures grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
                {[
                  ["Cantidad", qty(p.qty)],
                  ["Precio estimado", price(p.fill.price)],
                  ["Importe", money(p.fill.notional)],
                  ["Comisión de entrada", money(p.fill.fee)],
                  ["Coste extra al comprar", pct(p.fill.cost_pct, false, 3)],
                  ["Lo que perderías si llega al límite", money(p.risk_amount)],
                  ...(p.target_profit === null ? [] : [[p.target_profit > 0 ? "Lo que ganarías si llega al objetivo" : "Lo que perderías aunque llegue al objetivo", money(Math.abs(p.target_profit))]]),
                ].map(([k, v]) => (
                  <div key={k} className="contents"><dt className="text-faint">{k}</dt><dd className="text-right font-medium">{v}</dd></div>
                ))}
              </dl>
            )}
            {p.fill && p.target_profit !== null && p.target_profit <= 0 && (
              <Notice kind="warning">Tu objetivo está demasiado cerca: las comisiones se comen la ganancia. Para no perder, tiene que estar por encima de {price(p.breakeven)}.</Notice>
            )}
            {p.sized_by && p.fill && <p className="text-xs text-faint">La cantidad la limita: {p.sized_by}. Las dos cuentas incluyen comisiones y deslizamiento.</p>}
            <Checks checks={p.checks} />
          </div>
        )}
        {buy.error && <Notice kind="error">{buy.error.message}</Notice>}
        {done && <Notice>Compra simulada de {qty(done.qty)} {label(done.symbol)} a {price(done.entry_price)}.</Notice>}
        <Button type="submit" variant="buy" className="w-full" busy={buy.isPending} disabled={!valid || !p?.ok || preview.isPlaceholderData}>
          Comprar en simulación
        </Button>
      </form>
    </Panel>
  );
}

export default function PaperPage() {
  const account = useAccount();
  const status = useStatus();
  return (
    <Page
      title="Practicar"
      intro={`Compra y vende con dinero ficticio y ${status.data?.simulated ? "precios simulados" : "precios reales"}. Nada de lo que hagas aquí mueve dinero de verdad.`}
    >
      <div className="grid items-start gap-5 xl:grid-cols-[24rem_minmax(0,1fr)]">
        <Suspense fallback={<Loading />}><Ticket /></Suspense>
        <Result of={account}>
          {(a) => (
            <div className="min-w-0 space-y-4">
              <Panel title="Cuenta simulada" aside={`Comisión ${pct(a.fee_pct)}, deslizamiento ${a.slippage_bps} pb`}><AccountStats a={a} className="md:grid-cols-4" /></Panel>
              {!a.prices_reliable && <Notice kind="warning">Alguna posición no tiene precio reciente: sus salidas no se vigilan hasta que vuelva.</Notice>}
              <Panel title="Posiciones abiertas" flush><Positions positions={a.positions} /></Panel>
              <p className="text-xs text-faint">Los stops se vigilan cada 2 segundos mientras el servidor está encendido. Si se apaga, se comprueban al volver y se ejecutan al precio de ese momento.</p>
            </div>
          )}
        </Result>
      </div>
    </Page>
  );
}
