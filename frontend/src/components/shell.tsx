"use client";

import {
  Activity, Bell, Bot, BrainCircuit, CandlestickChart, FlaskConical, Gauge, History, LayoutDashboard, LogOut, Menu, Newspaper, PieChart, Radio,
  Settings, ShieldAlert, Store, Waypoints, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { api, useAction, useEvents, useMe, useRisk, useStatus } from "@/lib/api";
import { LiveProvider, useConnected } from "@/lib/live";
import { cx, Loading, Notice, Button } from "./ui";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/markets", label: "Markets", icon: Store },
  { href: "/charts", label: "Charts", icon: CandlestickChart },
  { href: "/technical-analysis", label: "Technical Analysis", icon: Gauge },
  { href: "/ai-intelligence", label: "AI Intelligence", icon: BrainCircuit, pending: true },
  { href: "/signals", label: "Trading Signals", icon: Radio },
  { href: "/strategies", label: "Strategies", icon: Waypoints, pending: true },
  { href: "/backtesting", label: "Backtesting", icon: FlaskConical, pending: true },
  { href: "/paper-trading", label: "Paper Trading", icon: Activity },
  { href: "/live-trading", label: "Live Trading", icon: Bot, pending: true },
  { href: "/portfolio", label: "Portfolio", icon: PieChart },
  { href: "/risk", label: "Risk Management", icon: ShieldAlert },
  { href: "/news", label: "News & Sentiment", icon: Newspaper, pending: true },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/history", label: "Trade History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

function DataStatus() {
  const { data, error } = useStatus();
  const connected = useConnected();
  let dot = "bg-caution";
  let text = "Comprobando datos";
  const main = data?.providers.find((p) => p.streaming) ?? data?.providers.find((p) => p.ok);
  if (error) [dot, text] = ["bg-down", "Servidor sin respuesta"];
  else if (data?.simulated) [dot, text] = ["bg-caution", "Datos simulados"];
  else if (data?.connected === false) [dot, text] = ["bg-down", "Sin datos de mercado"];
  else if (main && connected) [dot, text] = ["bg-up", `Datos reales, ${main.label} ${main.streaming ? "en directo" : "por consulta periódica"}`];
  else if (main) text = `Datos reales, ${main.label}. Reconectando la pantalla`;
  return (
    <Link href="/settings" className="flex min-w-0 items-center gap-2 text-xs text-soft hover:text-ink" title="Ver el estado de las conexiones">
      <span className={cx("size-2 shrink-0 rounded-full", dot)} aria-hidden />
      <span className="truncate">{text}</span>
    </Link>
  );
}

function Frame({ children, username }: { children: ReactNode; username: string }) {
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const status = useStatus();
  const risk = useRisk();
  const events = useEvents();
  const logout = useAction(() => api("/auth/logout", { method: "POST" }), [], () => {
    router.replace("/login");
  });
  useEffect(() => setOpen(false), [path]);
  const unread = events.data?.unread ?? 0;
  const blocked = risk.data?.kill_switch ? "Parada de emergencia activa" : risk.data?.breaker_reason;

  return (
    <div className="flex min-h-dvh">
      {open && <button type="button" aria-label="Cerrar menú" className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={cx("fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-line bg-panel transition-transform lg:sticky lg:top-0 lg:h-dvh lg:translate-x-0", open ? "translate-x-0" : "invisible -translate-x-full lg:visible")}>
        <div className="flex h-13 items-center justify-between border-b border-line px-4">
          <span className="font-bold [font-stretch:118%]">DARTAN TRADE</span>
          <button type="button" aria-label="Cerrar menú" className="lg:hidden" onClick={() => setOpen(false)}>
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <nav aria-label="Secciones" className="flex-1 overflow-y-auto py-2">
          {NAV.map((n) => {
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                aria-current={active ? "page" : undefined}
                className={cx("flex h-9 items-center gap-2.5 px-4 text-sm", active ? "bg-raised font-semibold text-ink shadow-[inset_2px_0_0_var(--color-info)]" : "text-soft hover:bg-raised/60 hover:text-ink")}
              >
                <n.icon className="size-4 shrink-0" aria-hidden />
                <span className={cx("flex-1 truncate", n.pending && "text-faint")}>{n.label}</span>
                {n.pending && <span className="text-2xs text-faint">pendiente</span>}
                {n.href === "/alerts" && unread > 0 && <span className="rounded-full bg-info-deep px-1.5 text-2xs font-semibold text-white">{unread > 99 ? "99+" : unread}</span>}
              </Link>
            );
          })}
        </nav>
        <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-soft">
          <span className="truncate">{username}</span>
          <button type="button" className="flex items-center gap-1.5 hover:text-ink" onClick={() => logout.mutate(undefined)}>
            <LogOut className="size-3.5" aria-hidden />
            Salir
          </button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="sticky top-0 z-20 flex h-13 items-center gap-3 border-b border-line bg-ground/95 px-4 backdrop-blur">
          <button type="button" aria-label="Abrir menú" aria-expanded={open} className="lg:hidden" onClick={() => setOpen(true)}>
            <Menu className="size-5" aria-hidden />
          </button>
          <DataStatus />
          <div className="ml-auto flex shrink-0 items-center gap-3 text-xs">
            {blocked && (
              <Link href="/risk" className="rounded-sm bg-down/15 px-2 py-1 font-medium text-down" title={blocked}>
                Órdenes bloqueadas
              </Link>
            )}
            <span className="rounded-sm border border-line px-2 py-1 font-medium text-soft" title="Las órdenes son simuladas. El modo real está deshabilitado.">
              Modo paper
            </span>
          </div>
        </div>
        {status.data?.simulated && (
          <div className="border-b border-caution/40 bg-caution/12 px-4 py-2 text-sm text-caution">
            <strong>Datos simulados.</strong> Todos los precios, velas y señales son sintéticos y no corresponden a ningún mercado real.
          </div>
        )}
        {status.data?.connected === false && (
          <div className="border-b border-down/40 bg-down/12 px-4 py-2 text-sm text-down">
            <strong>Sin datos de mercado.</strong> Ningún proveedor responde. Los precios mostrados son antiguos y no se admiten órdenes.
          </div>
        )}
        <main className="flex-1">{children}</main>
      </div>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const me = useMe();
  const status = (me.error as { status?: number } | null)?.status;
  const out = me.data === null || status === 401;
  useEffect(() => {
    if (out) router.replace("/login");
  }, [out, router]);
  if (me.data)
    return (
      <LiveProvider>
        <Frame username={me.data.username}>{children}</Frame>
      </LiveProvider>
    );
  return (
    <div className="grid min-h-dvh place-items-center p-5">
      {me.error && !out ? <Notice kind="error" action={<Button small onClick={() => me.refetch()}>Reintentar</Button>}>{me.error.message}</Notice> : <Loading />}
    </div>
  );
}
