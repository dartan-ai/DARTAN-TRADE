"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSpeed } from "./prefs";
import type {
  Account, Asset, AssetGroup, AlertEvent, AlertKind, AlertRule, Analysis, BacktestDetail, Backups, DailyView, PracticeView, FastView, ForecastView, GoalView, InsightDetail, InsightRow, MarketRow, MovesView, NewsRow, NewsSummary, BacktestRow, CandleData, Overview, Plan, PlanIdea, Risk, Side, Signal, Status, StrategyInfo, Timeframe, Trades, WatchRow, SocialPost, SocialView, TrainingView,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code = "error",
    readonly details: unknown = null,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${path}`, {
      method: init.method ?? "GET",
      headers: init.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "No hay conexión con el servidor de DARTAN TRADE.", "offline");
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const fallback = r.status >= 500 ? "El servidor de DARTAN TRADE no responde." : `Error ${r.status}`;
    throw new ApiError(r.status, data?.message ?? fallback, data?.code, data?.details);
  }
  return data as T;
}

export const query = (params: Record<string, string | number | null | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
};

const s = 1000;
const toSet = (names: string[]): ReadonlySet<string> => new Set(names);
export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: () => api<{ username: string; two_steps: boolean; recovery_left: number }>("/auth/me"), staleTime: 60 * s, retry: false });
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => api<Status>("/status"), refetchInterval: 10 * s });
export const useOverview = () =>
  useQuery({ queryKey: ["overview"], queryFn: () => api<Overview>("/market/overview"), refetchInterval: 5 * s });
/** El servidor completa los logotipos durante sus primeros minutos. */
export const useLogos = () =>
  useQuery({
    queryKey: ["logos"],
    queryFn: () => api<string[]>("/market/logos"),
    select: toSet,
    staleTime: 60 * s,
    refetchInterval: 60 * s,
  });
export const useWatchlist = (tf: Timeframe) =>
  useQuery({
    queryKey: ["watchlist", tf],
    queryFn: () => api<WatchRow[]>(`/watchlist${query({ timeframe: tf })}`),
    // Al arrancar, cada activo aparece en cuanto se calcula.
    refetchInterval: (q) => (q.state.data?.some((r) => !r.trend && !r.error) ? 3 * s : 30 * s),
    placeholderData: (p) => p,
  });
/** Con texto de búsqueda se mira en todos los grupos: quien busca «Apple» no tiene por qué saber en cuál está. */
export const useMarkets = (search: string, group: AssetGroup, theme = "", enabled = true) =>
  useQuery({
    queryKey: ["markets", search, search ? null : group + theme],
    enabled,
    queryFn: () => api<{ total: number; rows: MarketRow[] }>(`/market/list${query({ search, group: search ? undefined : group, theme: search ? undefined : theme, limit: 200 })}`),
    refetchInterval: 5 * s,
    // Al cambiar de grupo no se dejan a la vista los precios del anterior.
    placeholderData: (p, q) => (q?.queryKey[2] === (search ? null : group + theme) ? p : undefined),
  });
export const useSymbols = () =>
  useQuery({
    queryKey: ["symbols"],
    queryFn: () => api<Asset[]>("/market/symbols"),
    staleTime: 3600 * s,
  });
export const useCandles = (symbol: string, tf: Timeframe) =>
  useQuery({
    queryKey: ["candles", symbol, tf],
    enabled: symbol !== "",
    queryFn: () => api<CandleData>(`/market/candles${query({ symbol, timeframe: tf })}`),
    refetchInterval: 20 * s,
  });
export const useAnalysis = (symbol: string, tf: Timeframe) =>
  useQuery({
    queryKey: ["analysis", symbol, tf],
    enabled: symbol !== "",
    queryFn: () => api<Analysis>(`/analysis${query({ symbol, timeframe: tf })}`),
    refetchInterval: 30 * s,
  });
export const useSignals = (f: { symbol?: string; timeframe?: string; direction?: Side | ""; limit?: number } = {}) =>
  useQuery({ queryKey: ["signals", f], queryFn: () => api<Signal[]>(`/signals${query(f)}`), refetchInterval: 60 * s });
export function useAccount() {
  const [speed] = useSpeed();
  return useQuery({ queryKey: ["account"], queryFn: () => api<Account>("/paper/account"), refetchInterval: speed * s });
}
export const useEquity = () =>
  useQuery({
    queryKey: ["equity"],
    queryFn: () => api<{ time: number; equity: number; cash: number }[]>("/paper/equity"),
    refetchInterval: 60 * s,
  });
export const usePlans = () => useQuery({ queryKey: ["plans"], queryFn: () => api<Plan[]>("/plans"), refetchInterval: 10 * s });
export const usePlanIdeas = () => useQuery({ queryKey: ["plan-ideas"], queryFn: () => api<PlanIdea[]>("/plans/ideas"), staleTime: 3600 * s });
export const usePlanCurve = (id: number) =>
  useQuery({ queryKey: ["plan-curve", id], queryFn: () => api<{ time: number; equity: number }[]>(`/plans/${id}/curve`), refetchInterval: 60 * s });
export const useBackups = () => useQuery({ queryKey: ["backups"], queryFn: () => api<Backups>("/backups"), staleTime: 30 * s });
export const useTrades = (f: { symbol?: string; strategy?: string; start?: string; end?: string } = {}) =>
  useQuery({ queryKey: ["trades", f], queryFn: () => api<Trades>(`/paper/trades${query(f)}`), placeholderData: (p) => p });
export const useRisk = () => useQuery({ queryKey: ["risk"], queryFn: () => api<Risk>("/risk"), refetchInterval: 10 * s });
export const useKinds = () =>
  useQuery({ queryKey: ["kinds"], queryFn: () => api<AlertKind[]>("/alerts/kinds"), staleTime: Infinity });
export const useRules = () => useQuery({ queryKey: ["rules"], queryFn: () => api<AlertRule[]>("/alerts/rules") });
export const useEvents = () =>
  useQuery({
    queryKey: ["events"],
    queryFn: () => api<{ unread: number; events: AlertEvent[] }>("/alerts/events"),
    refetchInterval: 60 * s,
  });

export const useLeverage = () => useQuery({ queryKey: ["leverage"], queryFn: () => api<DailyView>("/bot/leverage"), refetchInterval: 5 * s });
export const usePractice = () => useQuery({ queryKey: ["practice"], queryFn: () => api<PracticeView>("/bot/practice"), refetchInterval: 5 * s });
export const useGoal = () => useQuery({ queryKey: ["goal"], queryFn: () => api<GoalView>("/bot/goal"), refetchInterval: 5 * s });
export const useFast = () => useQuery({ queryKey: ["fast"], queryFn: () => api<FastView>("/bot/fast"), refetchInterval: 2 * s });
export const useForecast = () => useQuery({ queryKey: ["forecast"], queryFn: () => api<ForecastView>("/bot/forecast"), refetchInterval: 60 * s });
export const useBot = () => useQuery({ queryKey: ["bot"], queryFn: () => api<DailyView>("/bot"), refetchInterval: 5 * s });
export const useMoves = () => useQuery({ queryKey: ["moves"], queryFn: () => api<MovesView>("/moves"), refetchInterval: (q) => (q.state.data?.checked_at ? 30 * s : 5 * s) });
export const useStrategies = () =>
  useQuery({ queryKey: ["strategies"], queryFn: () => api<StrategyInfo[]>("/strategies"), refetchInterval: 30 * s });
export const useStrategyPositions = () =>
  useQuery({ queryKey: ["strategy-positions"], queryFn: () => api<Record<string, number>>("/strategies/positions"), refetchInterval: 30 * s });
export const useBacktests = () =>
  useQuery({
    queryKey: ["backtests"],
    queryFn: () => api<BacktestRow[]>("/backtests"),
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 2 * s : false),
  });
export const useBacktest = (id: number | null) =>
  useQuery({
    queryKey: ["backtest", id],
    enabled: id !== null,
    queryFn: () => api<BacktestDetail>(`/backtests/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1 * s : false),
  });

export const useInsights = () =>
  useQuery({
    queryKey: ["insights"],
    queryFn: () => api<InsightRow[]>("/intelligence"),
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 2 * s : false),
  });
export const useInsight = (id: number | null) =>
  useQuery({
    queryKey: ["insight", id],
    enabled: id !== null,
    queryFn: () => api<InsightDetail>(`/intelligence/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1 * s : false),
  });
export interface NewsFilter {
  hours: number;
  topic?: string;
  asset?: string;
  sentiment?: string;
  events?: string;
  limit?: number;
}
export const useNews = (f: NewsFilter) =>
  useQuery({ queryKey: ["news", f], queryFn: () => api<NewsRow[]>(`/news${query({ ...f })}`), refetchInterval: 60 * s, placeholderData: (p) => p });
export const useNewsSummary = () =>
  useQuery({ queryKey: ["news-summary"], queryFn: () => api<NewsSummary>("/news/summary"), refetchInterval: (q) => (q.state.data?.sources.some((x) => x.ok === null) ? 5 * s : 60 * s) });

export const useSocial = () =>
  useQuery({ queryKey: ["social"], queryFn: () => api<SocialView>("/social"), refetchInterval: (q) => (q.state.data?.sources.some((x) => x.ok === null) ? 5 * s : 60 * s) });
export const useSocialPosts = (f: { asset?: string; tone?: string; skipped?: string; limit?: number }) =>
  useQuery({ queryKey: ["social-posts", f], queryFn: () => api<SocialPost[]>(`/social/posts${query(f)}`), refetchInterval: 60 * s, placeholderData: (p) => p });
export const useTraining = () =>
  useQuery({ queryKey: ["training"], queryFn: () => api<TrainingView>("/social/training"), refetchInterval: (q) => (q.state.data?.runs.length ? 600 * s : 15 * s) });

/** Mutación que refresca las vistas afectadas al terminar bien. */
export function useAction<V, R = unknown>(fn: (v: V) => Promise<R>, refresh: string[], onSuccess?: (r: R, v: V) => void) {
  const qc = useQueryClient();
  return useMutation<R, Error, V>({
    mutationFn: fn,
    onSuccess: async (r, v) => {
      onSuccess?.(r, v);
      await Promise.all(refresh.map((k) => qc.invalidateQueries({ queryKey: [k] })));
    },
  });
}
