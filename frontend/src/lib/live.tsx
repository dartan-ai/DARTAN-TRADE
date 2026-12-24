"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { Feed, QuoteStore } from "./feed";
import { notify } from "./notify";
import { useSpeed } from "./prefs";
import type { Quote } from "./types";

const Live = createContext<{ store: QuoteStore; connected: boolean } | null>(null);

export function LiveProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [store] = useState(() => new QuoteStore());
  const [connected, setConnected] = useState(false);

  const [speed] = useSpeed();
  useEffect(() => store.setSpeed(speed), [store, speed]);

  useEffect(() => {
    const feed = new Feed(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/ws`, {
      onState: setConnected,
      onLost: () => qc.invalidateQueries({ queryKey: ["me"] }), // si la sesión ha caducado, lleva al inicio de sesión
      onMessage: (topic, data) => {
        if (topic === "quotes") store.put(data as Quote[]);
        else if (topic === "signal") {
          qc.invalidateQueries({ queryKey: ["signals"] });
          qc.invalidateQueries({ queryKey: ["watchlist"] });
        } else if (topic === "alert") {
          const alert = data as { id: number; message: string; detail: string };
          qc.invalidateQueries({ queryKey: ["events"] });
          qc.invalidateQueries({ queryKey: ["rules"] });
          notify(alert.id, alert.message, alert.detail);
        } else if (topic === "account") for (const k of ["account", "trades", "equity", "risk"]) qc.invalidateQueries({ queryKey: [k] });
      },
    });
    const visible = () => document.visibilityState === "visible" && feed.wake();
    feed.open();
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", visible);
    window.addEventListener("online", feed.wake);
    return () => {
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", visible);
      window.removeEventListener("online", feed.wake);
      feed.stop();
    };
  }, [qc, store]);

  return <Live.Provider value={{ store, connected }}>{children}</Live.Provider>;
}

function useLive() {
  const v = useContext(Live);
  if (!v) throw new Error("LiveProvider no está montado");
  return v;
}

export const useConnected = () => useLive().connected;

/** Segundos desde el último precio nuevo, contados cada segundo. */
export function useLastPrice(): number | null {
  const { store } = useLive();
  const [age, setAge] = useState<number | null>(null);
  useEffect(() => {
    const count = () => setAge(store.lastAt === null ? null : Math.max(0, Math.round((Date.now() - store.lastAt) / 1000)));
    count();
    const timer = setInterval(count, 1000);
    return () => clearInterval(timer);
  }, [store]);
  return age;
}

/** El más reciente entre el precio en vivo y el que trae la tabla. */
export const newest = (live: Quote | undefined, listed: Quote | null | undefined): Quote | undefined =>
  live && listed ? (listed.received_at > live.received_at ? listed : live) : (live ?? listed ?? undefined);

export function useQuote(symbol: string): Quote | undefined {
  const { store } = useLive();
  return useSyncExternalStore(
    (f) => store.on(symbol, f),
    () => store.get(symbol),
    () => undefined,
  );
}
