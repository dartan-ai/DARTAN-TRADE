"use client";

import { useCallback, useSyncExternalStore } from "react";
import { type Speed, toSpeed } from "./feed";

const EVENT = "dartan-prefs";
const cache = new Map<string, { raw: string | null; value: unknown }>();

function read<T>(key: string, fallback: T): T {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(key);
  } catch {
    return fallback; // almacenamiento bloqueado por el navegador
  }
  const hit = cache.get(key);
  if (hit && hit.raw === raw) return hit.value as T;
  let value = fallback;
  try {
    if (raw !== null) value = JSON.parse(raw) as T;
  } catch {
    value = fallback;
  }
  cache.set(key, { raw, value });
  return value;
}

/** Preferencia de interfaz guardada en este navegador. Nunca se usa para datos sensibles. */
export function usePref<T>(name: string, fallback: T): [T, (v: T) => void] {
  const key = `dartan.${name}`;
  const value = useSyncExternalStore(
    (f) => {
      window.addEventListener(EVENT, f);
      window.addEventListener("storage", f);
      return () => {
        window.removeEventListener(EVENT, f);
        window.removeEventListener("storage", f);
      };
    },
    () => read(key, fallback),
    () => fallback,
  );
  const set = useCallback(
    (v: T) => {
      try {
        localStorage.setItem(key, JSON.stringify(v));
      } catch {
        cache.set(key, { raw: null, value: v });
      }
      window.dispatchEvent(new Event(EVENT));
    },
    [key],
  );
  return [value, set];
}

/** Cada cuántos segundos cambian los precios en este dispositivo. */
export function useSpeed(): [Speed, (v: Speed) => void] {
  const [saved, save] = usePref<Speed>("speed", 1);
  return [toSpeed(saved), save];
}
