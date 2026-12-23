"use client";

import dynamic from "next/dynamic";
import { AccountStats, Positions } from "@/components/account";
import { Empty, Loading, Page, Panel, Result } from "@/components/ui";
import { useAccount, useEquity } from "@/lib/api";
import { fullDateTime, money, pct } from "@/lib/format";

const EquityChart = dynamic(() => import("@/components/chart").then((m) => m.EquityChart), { ssr: false, loading: () => <Loading /> });

export default function PortfolioPage() {
  const account = useAccount();
  const equity = useEquity();
  return (
    <Page title="Mi cartera" intro="Composición y evolución de la cuenta simulada.">
      <Result of={account}>
        {(a) => {
          const parts = [{ name: "Efectivo", value: a.cash }, ...a.positions.map((p) => ({ name: p.symbol, value: p.value ?? 0 }))];
          return (
            <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_24rem]">
              <Panel title="Curva de capital" aside={`Desde el ${fullDateTime(a.started_at)}`} flush>
                <Result of={equity}>
                  {(e) => (e.length > 1 ? <EquityChart points={e} initial={a.initial_capital} /> : <Empty>La curva empieza a dibujarse a los cinco minutos.</Empty>)}
                </Result>
              </Panel>
              <Panel title="Cuenta"><AccountStats a={a} /></Panel>
              <Panel title="Posiciones" flush><Positions positions={a.positions} /></Panel>
              <Panel title="Distribución">
                <ul className="space-y-3 text-sm">
                  {parts.map((p) => (
                    <li key={p.name}>
                      <div className="figures flex justify-between"><span>{p.name}</span><span>{money(p.value)} <span className="text-faint">{pct((p.value / a.equity) * 100, false, 1)}</span></span></div>
                      <div className="mt-1 h-2 overflow-hidden rounded-full bg-raised"><div className="h-full rounded-full bg-brand" style={{ width: `${Math.max(0, Math.min(100, (p.value / a.equity) * 100))}%` }} /></div>
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>
          );
        }}
      </Result>
    </Page>
  );
}
