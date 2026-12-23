export type Timeframe = "1m" | "5m" | "15m" | "30m" | "1h" | "4h" | "1d" | "1w";
export const TIMEFRAMES: Timeframe[] = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"];

export interface Quote {
  symbol: string;
  provider: string;
  market: string;
  last: number;
  bid: number | null;
  ask: number | null;
  change_pct: number | null;
  change_basis: "24h" | "utc_day";
  high: number | null;
  low: number | null;
  base_volume: number | null;
  quote_volume: number | null;
  simulated: boolean;
  received_at: number;
  spread_pct: number | null;
  fresh?: boolean;
}

export type Trend = "up" | "down" | "range";
export type Bias = "bullish" | "bearish" | "neutral";
export type Side = "long" | "short";

export interface WatchRow {
  symbol: string;
  quote: Quote | null;
  trend: { direction: Trend; label: string; strength: number; phase: string } | null;
  signal: { direction: Side | null; side: Side; score: number; summary: string } | null;
  error: string | null;
}

export interface Overview {
  global:
    | {
        available: true;
        source: string;
        market_cap_usd: number;
        volume_usd: number;
        btc_dominance: number;
        market_cap_change_24h: number | null;
      }
    | { available: false; reason: string };
  provider: string | null;
  simulated: boolean;
  change_basis: "24h" | "utc_day";
  min_volume: number;
  markets: number;
  provider_volume: number;
  most_traded: Quote[];
  gainers: Quote[];
  losers: Quote[];
}

export interface Quality {
  received: number;
  accepted: number;
  rejected: number;
  missing: number;
  last_closed: number | null;
  stale: boolean;
  usable: boolean;
}

export type Series = (number | null)[];

export interface CandleData {
  symbol: string;
  timeframe: Timeframe;
  provider: string;
  market: string;
  simulated: boolean;
  from_storage: boolean;
  quality: Quality;
  candles: [number, number, number, number, number, number][];
  indicators: Record<string, Series>;
}

export interface Evidence {
  family: string;
  label: string;
  verdict: "for" | "against" | "neutral";
  weight: number;
  detail: string;
}

export interface Plan {
  entry: number;
  stop_loss: number;
  take_profit: number;
  stop_pct: number;
  reward_risk: number;
  method: string;
}

export interface HigherRow {
  timeframe: Timeframe;
  direction: Trend | null;
  label: string;
  strength: number | null;
  phase: string | null;
}

export interface Level {
  price: number;
  touches: number;
  last_time: number;
}

export interface MarketState {
  direction: Trend;
  label: string;
  strength: number;
  phase: string;
  criteria: { name: string; bias: Bias; detail: string }[];
  conditions: { code: string; label: string; bias: Bias; detail: string }[];
  supports: Level[];
  resistances: Level[];
  fibonacci: { direction: "up" | "down"; high: number; low: number; levels: { ratio: number; price: number }[] } | null;
  indicators: Record<string, number | null>;
  candle_time: number;
  close: number;
}

export interface Evaluation {
  direction: Side | null;
  side: Side;
  score: number;
  triggers: string[];
  evidence: Evidence[];
  blockers: string[];
  risks: string[];
  plan: Plan | null;
  summary: string;
  higher: HigherRow[];
}

export interface Analysis {
  symbol: string;
  timeframe: Timeframe;
  provider: string;
  market: string;
  simulated: boolean;
  from_storage: boolean;
  quality: Quality;
  state: MarketState | null;
  evaluation: Evaluation | null;
  reason: string | null;
}

export interface Signal {
  id: number;
  symbol: string;
  timeframe: Timeframe;
  direction: Side;
  score: number;
  price: number;
  provider: string;
  market: string;
  simulated: boolean;
  candle_time: number;
  closed_at: number;
  created_at: string;
  summary: string;
  triggers: string[];
  evidence: Evidence[];
  risks: string[];
  plan: Plan | null;
  higher: HigherRow[];
  trend: string;
  phase: string;
  indicators: Record<string, number | null>;
}

export interface Position {
  id: number;
  symbol: string;
  provider: string;
  market: string;
  simulated_data: boolean;
  status: "open" | "closed";
  qty: number;
  entry_price: number;
  entry_fee: number;
  stop_loss: number;
  take_profit: number | null;
  trailing_pct: number | null;
  initial_risk: number;
  signal_id: number | null;
  strategy: string | null;
  opened_at: string;
  pnl: number;
  pnl_pct: number;
  r_multiple: number | null;
  mark?: number;
  mark_fresh?: boolean;
  value?: number;
  exit_price?: number;
  exit_fee?: number;
  exit_label?: string;
  closed_at?: string;
}

export interface Account {
  initial_capital: number;
  equity: number;
  cash: number;
  invested: number;
  exposure_pct: number;
  realized_pnl: number;
  unrealized_pnl: number;
  total_pnl: number;
  total_pnl_pct: number;
  day_pnl: number;
  daily_loss_pct: number;
  drawdown_pct: number;
  fee_pct: number;
  slippage_bps: number;
  prices_reliable: boolean;
  started_at: string;
  positions: Position[];
}

export interface Check {
  code: string;
  label: string;
  ok: boolean;
  detail: string;
}

export interface Preview {
  ok: boolean;
  error: string | null;
  qty: number;
  sized_by: string | null;
  provider: string;
  market: string;
  simulated_data: boolean;
  risk_amount: number;
  checks: Check[];
  fill: { price: number; reference: number; fee: number; notional: number; cost_pct: number; levels: number } | null;
}

export interface Group {
  key: string;
  trades: number;
  pnl: number;
  win_rate: number;
}

export interface Trades {
  total: number;
  trades: Position[];
  stats: {
    trades: number;
    wins: number;
    losses: number;
    net_pnl: number;
    win_rate: number | null;
    profit_factor: number | null;
    expectancy: number | null;
    avg_win: number | null;
    avg_loss: number | null;
    fees: number;
    execution_cost: number;
    max_drawdown: number | null;
    by_symbol: Group[];
    by_strategy: Group[];
    by_reason: Group[];
    by_day: Group[];
    by_week: Group[];
    by_month: Group[];
  };
}

export interface RiskSettings {
  risk_per_trade_pct: number;
  max_open_positions: number;
  max_total_exposure_pct: number;
  max_asset_exposure_pct: number;
  max_correlated_exposure_pct: number;
  correlation_threshold: number;
  daily_loss_limit_pct: number;
  max_drawdown_pct: number;
}

export interface Risk {
  settings: RiskSettings;
  kill_switch: boolean;
  breaker_reason: string | null;
  breaker_until: string | null;
  usage: {
    daily_loss_pct: number;
    drawdown_pct: number;
    exposure_pct: number;
    open_positions: number;
    prices_reliable: boolean;
    equity: number;
  };
}

export interface AlertKind {
  kind: string;
  label: string;
  scope: "price" | "candle" | "system";
  threshold: boolean;
}

export interface AlertRule {
  id: number;
  kind: string;
  label: string;
  scope: "price" | "candle" | "system";
  symbol: string | null;
  timeframe: Timeframe | null;
  threshold: number | null;
  telegram: boolean;
  enabled: boolean;
  last_fired_at: string | null;
}

export interface AlertEvent {
  id: number;
  kind: string;
  label: string;
  severity: "info" | "warning" | "critical";
  symbol: string | null;
  message: string;
  telegram_status: string | null;
  read: boolean;
  created_at: string;
}

export interface Status {
  version: string;
  environment: string;
  mode: string;
  live_trading: boolean;
  simulated: boolean;
  quote_currency: string;
  connected: boolean | null;
  last_scan: number | null;
  scan_timeframes: Timeframe[];
  providers: {
    name: string;
    label: string;
    simulated: boolean;
    ok: boolean | null;
    error: string | null;
    last_success: number | null;
    streaming: boolean;
    priority: number;
  }[];
  database: string;
  store: string;
  telegram_configured: boolean;
}

export type Params = Record<string, number>;

export interface StrategyParam {
  key: string;
  label: string;
  default: number;
  min: number;
  max: number;
  step: number;
  integer: boolean;
  grid: number[];
  hint: string;
}

export interface StrategyInfo {
  key: string;
  name: string;
  summary: string;
  entry: string;
  exit: string;
  fits: string;
  timeframes: Timeframe[];
  variants: number;
  params: StrategyParam[];
  config: {
    params: Params;
    timeframe: Timeframe;
    symbols: string[];
    enabled: boolean;
    activity: Record<string, { candle: number; text: string; at: string }>;
  } | null;
}

export type Method = "fixed" | "oos" | "walk_forward";

export interface BacktestSummary {
  name: string;
  params: Params;
  level: Verdict["level"];
  title: string;
  benchmark: number;
  total_return: number;
  sharpe: number | null;
  max_drawdown: number;
  trades: number;
}

export interface BacktestRow {
  id: number;
  symbol: string;
  timeframe: Timeframe;
  method: Method;
  status: "running" | "done" | "failed" | "cancelled";
  error: string | null;
  progress: number | null;
  phase: string | null;
  created_at: string;
  summary: Record<string, BacktestSummary> | null;
  request: {
    start: number;
    end: number;
    capital: number;
    costs: { fee_pct: number; slippage_bps: number; spread_bps: number };
    limits: RiskSettings;
  };
}

export interface BacktestMetrics {
  days: number;
  final_equity: number;
  total_return: number;
  annual_return: number | null;
  sharpe: number | null;
  sortino: number | null;
  max_drawdown: number;
  trades: number;
  win_rate: number | null;
  profit_factor: number | null;
  expectancy: number | null;
  expectancy_r: number | null;
  avg_win: number | null;
  avg_loss: number | null;
  fees: number;
  slippage: number;
  gross_pnl: number;
  time_in_market: number;
}

export interface Verdict {
  level: "insufficient" | "negative" | "inconclusive" | "unconfirmed" | "favorable";
  title: string;
  text: string;
  trades: number;
  trials: number;
  mean_r: number | null;
  low: number | null;
  high: number | null;
}

export interface Fold {
  from: number;
  to: number;
  params: Params;
  chosen: boolean;
  train_sharpe: number | null;
  train_return: number;
  sharpe: number | null;
  return: number;
  trades: number;
}

export interface StrategyResult {
  name: string;
  params: Params;
  from: number;
  to: number;
  metrics: BacktestMetrics;
  benchmark: BacktestMetrics;
  in_sample: { sharpe: number | null; total_return: number | null } | null;
  folds: Fold[];
  variants: number;
  verdict: Verdict;
  histogram: { from: number; to: number; count: number }[];
  curve: [number, number, number][];
  trades: { entry_time: number; exit_time: number; entry: number; exit: number; qty: number; pnl: number; fees: number; slippage: number; r: number; reason: string }[];
}

export interface BacktestDetail extends BacktestRow {
  result?: {
    strategies: Record<string, StrategyResult>;
    data: {
      provider: string;
      market: string;
      simulated: boolean;
      candles: number;
      from: number;
      to: number;
      missing: number;
      limited: boolean;
      price_change: number;
      exposure_pct: number;
    };
  };
}
