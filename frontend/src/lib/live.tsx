"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { notify } from "./notify";
import type { Quote } from "./types";

/** Precios en memoria fuera de React: solo se vuelve a pintar lo que muestra el activo que cambia. */
class QuoteStore {
  private quotes = new Map<string, Quote>();
  private listeners = new Map<string, Set<() => void>>();

  put(list: Quote[]) {
    for (const q of list) {
      this.quotes.set(q.symbol, q);
      this.listeners.get(q.symbol)?.forEach((f) => f());
    }
  }
  get = (symbol: string) => this.quotes.get(symbol);
  on(symbol: string, f: () => void) {
    const set = this.listeners.get(symbol) ?? new Set();
    this.listeners.set(symbol, set.add(f));
    return () => void set.delete(f);
  }
}

const Live = createContext<{ store: QuoteStore; connected: boolean } | null>(null);

export function LiveProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [store] = useState(() => new QuoteStore());
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout>;
    let watchdog: ReturnType<typeof setTimeout>;
    let attempts = 0;
    let stopped = false;

    // El servidor envía algo cada 20 s como máximo; más silencio es una conexión muerta.
    const alive = () => {
      clearTimeout(watchdog);
      watchdog = setTimeout(() => ws?.close(), 45_000);
    };
    const open = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/api/ws`);
      ws.onopen = () => {
        attempts = 0;
        setConnected(true);
        alive();
      };
      ws.onmessage = (e) => {
        alive();
        const { topic, data } = JSON.parse(e.data);
        if (topic === "quotes") store.put(data);
        else if (topic === "signal") {
          qc.invalidateQueries({ queryKey: ["signals"] });
          qc.invalidateQueries({ queryKey: ["watchlist"] });
        } else if (topic === "alert") {
          qc.invalidateQueries({ queryKey: ["events"] });
          qc.invalidateQueries({ queryKey: ["rules"] });
          notify(data.id, data.message, data.detail);
        } else if (topic === "account") for (const k of ["account", "trades", "equity", "risk"]) qc.invalidateQueries({ queryKey: [k] });
      };
      ws.onclose = () => {
        clearTimeout(watchdog);
        setConnected(false);
        if (stopped) return;
        timer = setTimeout(open, Math.min(30_000, 1000 * 2 ** attempts++));
        qc.invalidateQueries({ queryKey: ["me"] }); // si la sesión ha caducado, lleva al inicio de sesión
      };
    };
    open();
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearTimeout(watchdog);
      ws?.close();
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
