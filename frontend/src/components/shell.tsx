"use client";

import {
  Activity, Bell, Bot, BotMessageSquare, BrainCircuit, CandlestickChart, ChartNoAxesCombined, FlaskConical, Gauge, GraduationCap, History, House, Layers, LogOut, Menu, MessagesSquare, Newspaper, PieChart,
  Radio, Settings, ShieldCheck, Waypoints, X, Zap,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { api, useAction, useEvents, useMe, useRisk, useStatus } from "@/lib/api";
import { SPEEDS } from "@/lib/feed";
import { LiveProvider, useConnected, useLastPrice } from "@/lib/live";
import { useSpeed } from "@/lib/prefs";
import { HelpButton } from "./help/panel";
import { Logo } from "./logo";
import { cx, Loading, Notice, Button } from "./ui";

const HOME = { href: "/", label: "Inicio", icon: House };
const PRICES = { href: "/markets", label: "Precios", icon: ChartNoAxesCombined };
const SIGNALS = { href: "/signals", label: "Señales", icon: Radio };
const PRACTICE = { href: "/paper-trading", label: "Practicar", icon: Activity };
const ALERTS = { href: "/alerts", label: "Avisos", icon: Bell };

const NAV = [
  { title: null, items: [HOME, { href: "/help", label: "Empieza aquí", icon: GraduationCap }] },
  {
    title: "Mirar el mercado",
    items: [PRICES, { href: "/charts", label: "Gráfico", icon: CandlestickChart }, { href: "/moves", label: "Movimientos fuertes", icon: Zap }, { href: "/news", label: "Noticias", icon: Newspaper }, { href: "/social", label: "Qué dice la gente", icon: MessagesSquare }, ALERTS],
  },
  {
    title: "Operar con dinero ficticio",
    items: [
      { href: "/bot", label: "Bot automático", icon: BotMessageSquare },
      PRACTICE,
      { href: "/plans", label: "Planes de inversión", icon: Layers },
      { href: "/portfolio", label: "Mi cartera", icon: PieChart },
      { href: "/history", label: "Historial", icon: History },
      { href: "/risk", label: "Límites de riesgo", icon: ShieldCheck },
    ],
  },
  {
    title: "Analizar",
    items: [
      SIGNALS,
      { href: "/technical-analysis", label: "Análisis técnico", icon: Gauge },
      { href: "/ai-intelligence", label: "Análisis con IA", icon: BrainCircuit },
      { href: "/strategies", label: "Estrategias", icon: Waypoints },
      { href: "/backtesting", label: "Probar con el pasado", icon: FlaskConical },
    ],
  },
  {
    title: "Aplicación",
    items: [
      { href: "/settings", label: "Ajustes", icon: Settings },
      { href: "/live-trading", label: "Trading real", icon: Bot },
    ],
  },
];
const QUIET = 20; // segundos sin un precio nuevo para dejar de decir que va en directo
const TABS = [HOME, PRICES, SIGNALS, PRACTICE];

const isActive = (href: string, path: string) => (href === "/" ? path === "/" : path.startsWith(href));

/** En directo o no, cuándo llegó el último precio y cada cuánto cambian. En el móvil ocupa su propia línea. */
function LiveStatus() {
  const { data, error } = useStatus();
  const connected = useConnected();
  const age = useLastPrice();
  const [speed, setSpeed] = useSpeed();
  // Las acciones van por su propio canal: aquí se dice cómo llegan los precios principales.
  const main = data?.providers.find((p) => p.streaming && p.name !== "kraken_tokens") ?? data?.providers.find((p) => p.ok);
  const last = age === null ? "Esperando el primer precio" : `Último precio hace ${age < 60 ? `${age} s` : `${Math.floor(age / 60)} min`}`;
  let dot = "bg-caution";
  let text = "Comprobando datos";
  if (!connected) text = "Reconectando";
  else if (error) [dot, text] = ["bg-down", "Servidor sin respuesta"];
  else if (data?.simulated) text = "Precios simulados";
  else if (data?.connected === false) [dot, text] = ["bg-down", "Sin datos de mercado"];
  else if (age !== null && age > QUIET) text = "Sin precios nuevos";
  else if (main) [dot, text] = ["bg-up", "En directo"];
  return (
    <div className="order-last flex w-full min-w-0 items-center justify-between gap-3 border-t border-line/60 py-1 lg:order-none lg:w-auto lg:border-0 lg:py-0">
      <Link href="/settings" className="flex min-h-11 min-w-0 items-center gap-2.5 text-sm hover:text-ink" title="Ver el estado de las conexiones">
        <span className={cx("size-2.5 shrink-0 rounded-full", dot)} aria-hidden />
        <span className="min-w-0 lg:flex lg:items-baseline lg:gap-2">
          <span className="block truncate font-medium">{text}{main && dot === "bg-up" && <span className="font-normal text-soft"> desde {main.label}</span>}</span>
          <span className="figures block truncate text-xs text-soft">{last}</span>
        </span>
      </Link>
      <div role="group" aria-label="Cada cuánto cambian los precios" className="flex shrink-0 items-center gap-2 text-xs text-soft">
        Cada
        <span className="flex overflow-hidden rounded-sm border border-line">
          {SPEEDS.map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={v === speed}
              aria-label={v === 1 ? "Cada segundo" : `Cada ${v} segundos`}
              onClick={() => setSpeed(v)}
              className={cx("h-8 min-w-11 px-2 text-sm pointer-coarse:h-11", v === speed ? "bg-raised font-semibold text-brand" : "text-soft hover:bg-raised hover:text-ink")}
            >
              {v} s
            </button>
          ))}
        </span>
      </div>
    </div>
  );
}

function Unread({ n }: { n: number }) {
  if (!n) return null;
  return (
    <span className="grid h-5 min-w-5 place-items-center rounded-full bg-brand px-1.5 text-2xs font-bold text-on-brand">
      {n > 99 ? "99+" : n}
      <span className="sr-only"> sin leer</span>
    </span>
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
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);
  const unread = events.data?.unread ?? 0;
  const blocked = risk.data?.kill_switch ? "Parada de emergencia activa" : risk.data?.breaker_reason;
  const inTabs = TABS.some((t) => isActive(t.href, path));

  return (
    <div className="flex min-h-dvh">
      {open && <button type="button" aria-label="Cerrar menú" className="fixed inset-0 z-40 bg-black/70 lg:hidden" onClick={() => setOpen(false)} />}
      <aside
        className={cx(
          "fixed inset-y-0 right-0 z-50 flex w-[min(20rem,88vw)] flex-col border-l border-line bg-panel pt-[env(safe-area-inset-top,0px)] pb-[env(safe-area-inset-bottom,0px)] transition-transform duration-200",
          "lg:sticky lg:top-0 lg:right-auto lg:h-dvh lg:w-64 lg:translate-x-0 lg:border-l-0 lg:border-r",
          open ? "translate-x-0" : "invisible translate-x-full lg:visible",
        )}
      >
        <div className="flex h-16 shrink-0 items-center justify-between px-5">
          <Logo />
          <button type="button" aria-label="Cerrar menú" className="-mr-3 grid size-11 place-items-center lg:hidden" onClick={() => setOpen(false)}>
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <nav aria-label="Secciones" className="flex-1 space-y-4 overflow-y-auto overscroll-contain px-3 pb-4">
          {NAV.map((g) => (
            <div key={g.title ?? "inicio"}>
              {g.title && <p className="px-3 pb-1 text-2xs font-medium text-faint">{g.title}</p>}
              {g.items.map((n) => {
                const active = isActive(n.href, path);
                return (
                  <Link
                    key={n.href}
                    href={n.href}
                    aria-current={active ? "page" : undefined}
                    className={cx(
                      "flex h-10 items-center gap-3 rounded-sm px-3 text-sm transition-colors pointer-coarse:h-12 pointer-coarse:text-base",
                      active ? "bg-raised font-semibold text-ink" : "text-soft hover:bg-raised/60 hover:text-ink",
                    )}
                  >
                    <n.icon className={cx("size-4.5 shrink-0", active && "text-brand")} aria-hidden />
                    <span className="flex-1 truncate">{n.label}</span>
                    {n.href === "/alerts" && <Unread n={unread} />}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="flex shrink-0 items-center justify-between border-t border-line px-5 py-2 text-sm text-soft">
          <span className="truncate">{username}</span>
          <button type="button" className="flex min-h-11 items-center gap-2 hover:text-ink" onClick={() => logout.mutate(undefined)}>
            <LogOut className="size-4" aria-hidden />
            Salir
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="sticky top-0 z-30 border-b border-line bg-ground pt-[env(safe-area-inset-top,0px)]">
          <div className="flex min-h-14 flex-wrap items-center gap-x-3 px-4 lg:flex-nowrap lg:px-8">
            <span className="flex h-14 items-center lg:hidden"><Logo mark /></span>
            <LiveStatus />
            <div className="ml-auto flex shrink-0 items-center gap-2 text-sm">
              {blocked && (
                <Link href="/risk" className="flex min-h-9 items-center rounded-full bg-down/15 px-3 font-medium text-down" title={blocked}>
                  Compras bloqueadas
                </Link>
              )}
              {risk.data?.mode === "analysis" && <Link href="/live-trading" className="flex min-h-9 items-center rounded-full bg-info/15 px-3 font-medium text-info" title="No se compra nada hasta que vuelvas al modo Práctica">Solo análisis</Link>}
              <span className="hidden items-center rounded-full border border-line px-3 py-1 text-soft sm:flex" title="Todas las compras son simuladas. Esta versión no puede mover dinero real.">
                Dinero ficticio
              </span>
              <HelpButton key={path} path={path} />
              <Link href="/alerts" aria-label={unread ? `Avisos, ${unread} sin leer` : "Avisos"} className="relative -mr-2.5 grid size-11 place-items-center rounded-full text-soft hover:bg-raised hover:text-ink lg:hidden">
                <Bell className="size-5" aria-hidden />
                {unread > 0 && <span className="absolute right-2.5 top-2.5 size-2.5 rounded-full border-2 border-ground bg-brand" aria-hidden />}
              </Link>
            </div>
          </div>
        </div>
        {status.data?.simulated && (
          <div className="border-b border-caution/40 bg-caution/12 px-4 py-2 text-sm text-caution lg:px-8">
            <strong>Precios simulados.</strong> Todos los precios y señales son inventados y no corresponden a ningún mercado real.
          </div>
        )}
        {status.data?.connected === false && (
          <div className="border-b border-down/40 bg-down/12 px-4 py-2 text-sm text-down lg:px-8">
            <strong>Sin datos de mercado.</strong> Ningún proveedor responde. Los precios que ves son antiguos y no se puede comprar.
          </div>
        )}
        <main className="flex-1 pb-[calc(4.5rem+env(safe-area-inset-bottom,0px))] lg:pb-0">{children}</main>
      </div>

      <nav aria-label="Principal" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-panel pb-[env(safe-area-inset-bottom,0px)] lg:hidden">
        <div className="mx-auto grid h-16 max-w-xl grid-cols-5">
          {TABS.map((t) => {
            const active = isActive(t.href, path);
            return (
              <Link key={t.href} href={t.href} aria-current={active ? "page" : undefined} className={cx("flex flex-col items-center justify-center gap-1 text-2xs font-medium active:opacity-70", active ? "text-brand" : "text-soft")}>
                <t.icon className="size-5.5" aria-hidden />
                {t.label}
              </Link>
            );
          })}
          <button type="button" aria-expanded={open} onClick={() => setOpen(true)} className={cx("flex flex-col items-center justify-center gap-1 text-2xs font-medium active:opacity-70", inTabs ? "text-soft" : "text-brand")}>
            <Menu className="size-5.5" aria-hidden />
            Más
          </button>
        </div>
      </nav>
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
