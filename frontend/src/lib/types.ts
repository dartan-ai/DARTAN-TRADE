export type Timeframe = "1m" | "5m" | "15m" | "30m" | "1h" | "4h" | "1d" | "1w";
export const TIMEFRAMES: Timeframe[] = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"];

export interface Quote {
  symbol: string;
  provider: string;
  market: string;
  last: number;
  mark: number;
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

export type AssetGroup = "crypto" | "stock" | "fund" | "metal" | "forex";
export interface Asset { symbol: string; providers: string[]; group: AssetGroup; name: string | null }

export interface MarketRow extends Quote { name: string | null; open: boolean }

export interface PlanItem {
  symbol: string; name: string | null; share: number; qty: number; entry_price: number; price: number; paid: number; value: number; pnl: number; pnl_pct: number; fresh: boolean;
}
export interface Plan {
  id: number; name: string; amount: number; value: number; pnl: number; pnl_pct: number; reliable: boolean; items: PlanItem[]; created_at: string; closed_at: string | null;
}
export interface PlanIdea { key: string; name: string; about: string; items: { symbol: string; name: string | null; weight: number }[] }
export interface PlanPreview {
  ok: boolean;
  items: { symbol: string; name: string | null; share: number; open: boolean; error: string | null; price: number | null; qty: number | null }[];
  fees: number;
  entry_cost: number | null;
  past:
    | { ok: false; skipped: string[] }
    | { ok: true; days: number; since: number; limited_by: string | null; final: number; change_pct: number; worst_drop_pct: number; curve: { time: number; equity: number }[] };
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
  plain_label: string;
  plain: string;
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
  plain: { headline: string; happened: string[]; score: string; note: string };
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
  breakeven: number;
  target_profit: number | null;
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

export interface Backups {
  supported: boolean;
  folder: string;
  error: string | null;
  items: { name: string; created_at: string; size: number }[];
}

export interface Risk {
  mode: "analysis" | "paper";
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
  help: string;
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
  cooldown_minutes: number;
  last_fired_at: string | null;
}

export interface AlertEvent {
  id: number;
  kind: string;
  label: string;
  severity: "info" | "warning" | "critical";
  symbol: string | null;
  message: string;
  detail: string;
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
  telegram: { bot: string; chat: string } | null;
  mobile_url: string | null;
  remote_url: string | null;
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

export type Sentiment = "positive" | "neutral" | "negative";

export interface NewsRow {
  id: number;
  title: string;
  url: string;
  summary: string;
  source: string;
  official: boolean;
  published_at: string;
  old: boolean;
  topic: string;
  assets: string[];
  event: string | null;
  sentiment: Sentiment | null;
  score: number | null;
  words: { text: string; weight: number }[];
  repeated: boolean;
}

export interface Mood {
  stories: number;
  positive: number;
  neutral: number;
  negative: number;
  balance: number | null;
}

export interface NewsSummary {
  disabled: string | null;
  mood: { overall: Mood; assets: (Mood & { asset: string })[]; stored: number; min_stories: number; hours: number };
  sources: { key: string; name: string; official: boolean; ok: boolean | null; error: string | null; last_success: number | null; items: number; dropped: number }[];
  topics: Record<string, string>;
  calendar: { checked: string; events: { date: string; days: number; bank: string; url: string }[] };
  model: {
    labels_by: string;
    train_headlines: number;
    test: { headlines: number; accuracy: number; baseline_accuracy: number; opposite: number };
    test_from: string;
    test_until: string;
  };
}

export interface Conclusion {
  kind: string;
  title: string;
  text: string;
}

export interface DayFacts {
  day: string;
  complete: boolean;
  btc_pct: number | null;
  social: {
    posts: number;
    discarded: number;
    positive: number;
    neutral: number;
    negative: number;
    balance: number | null;
    assets: { asset: string; posts: number }[];
  };
  conclusions: Conclusion[];
}

export interface Upcoming {
  at: number;
  kind: string;
  title: string;
  url: string | null;
  asset: string | null;
  sure: boolean;
}

export interface Growing {
  kind: "asset" | "word";
  name: string;
  accounts: number;
  times: number;
  example?: string;
  url?: string;
}

export interface SocialReview extends DayFacts {
  from: number;
  until: number;
}

export interface SocialView {
  disabled: string | null;
  days: DayFacts[];
  reviews: SocialReview[];
  review_track: SocialView["track"];
  agenda: Upcoming[];
  growing: Growing[];
  track: { days: number; hits: number; enough: boolean; needed: number };
  sources: { key: string; name: string; ok: boolean | null; error: string | null; last_success: number | null }[];
  model: { test: { accuracy: number; baseline_accuracy: number } };
  keep_days: number;
}

export interface SocialPost {
  id: number;
  source: string;
  text: string;
  url: string;
  published_at: string;
  assets: string[];
  tone: Sentiment;
  skipped: string | null;
}

export interface TrainingRun {
  at: string;
  error: number;
  candidates: { key: string; name: string; error: number; level: "better" | "worse" | "inconclusive" | "insufficient" }[];
  winner: string | null;
  assets: number;
  candles: number;
  from: number;
}

export interface TrainingView {
  disabled: string | null;
  running: boolean;
  used: number;
  runs: TrainingRun[];
}

export interface InsightRow {
  id: number;
  symbol: string;
  timeframe: Timeframe;
  status: "running" | "done" | "failed" | "cancelled";
  error: string | null;
  created_at: string;
  finished_at: string | null;
  progress: number | null;
  phase: string | null;
}

export type Compared = "better" | "worse" | "inconclusive" | "insufficient";
type Maybe<T> = ({ available: true } & T) | { available: false; reason: string };

export interface Regime {
  id: number;
  name: string;
  side: Trend;
  volatility: number;
}

export interface InsightResult {
  span: string;
  horizon: number;
  valid_until: number;
  fee_pct: number;
  limits: string[];
  report: { key: string; title: string; text: string }[];
  data: { provider: string; market: string; simulated: boolean; candles: number; from: number; to: number; missing: number };
  volatility: Maybe<{
    publish: boolean;
    reference: string;
    error_model: number;
    error_reference: number;
    relative: number;
    expected_pct: number;
    current_pct: number;
    percentile: number;
    range: { price: number; low: number; high: number; coverage: number; measured: number };
  }>;
  direction: Maybe<{
    models: { key: string; name: string; log_loss: number; auc: number | null; accuracy: number; level: Compared; relative: number }[];
    best: string;
    publish: boolean;
    tested: number;
    reference: { log_loss: number; accuracy: number; up_share: number };
    missing: string[];
    calibration: { from: number; to: number; predicted: number; observed: number; count: number }[];
    importance: { name: string; loss: number }[];
    prediction: { probability_up: number } | null;
  }>;
  regimes: Maybe<{
    current: Regime & { probability: number; age: number };
    groups: (Regime & { share: number; duration: number | null; move: number | null })[];
    usual_move: number;
    timeline: [number, number, number][];
  }>;
  anomalies: Maybe<{
    now: boolean;
    latest: { time: number; change_pct: number; causes: { name: string; z: number }[] }[];
    measured_rate: number;
    move_after: number | null;
    usual_move: number;
  }>;
  signals: Maybe<{
    tested: number;
    level: Compared;
    auc: number | null;
    publish: boolean;
    live: string[];
    scores: { strategy: string; probability: number }[];
    by_strategy: { name: string; trades: number; win_rate: number; mean_r: number }[];
  }>;
  patterns: {
    rows: { key: string; name: string; bias: Bias; count: number; mean: number | null; low: number | null; high: number | null; level: "higher" | "lower" | "none" | "insufficient"; up_share: number | null; ago: number | null }[];
    usual: number;
    usual_up: number;
  };
  statistics: {
    annual_volatility: number;
    skew: number;
    excess_kurtosis: number;
    autocorrelation: number;
    volatility_memory: number;
    max_drawdown: number;
    var_95: number;
    shortfall_95: number;
    best: number;
    worst: number;
  };
}

export interface InsightDetail extends InsightRow {
  result: InsightResult | null;
}

export interface BotReading {
  symbol: string;
  score: number | null;
  checks: { key: string; ok: boolean; text: string }[];
  move_pct: number | null;
  action: "buy" | "sell" | "hold" | "wait" | "none";
  text: string;
}

/** Lo que tienen en común los bots. */
export interface BotBase {
  /** Segundos desde 1970 en que miró el mercado por última vez, si hace demasiado. */
  late_since: number | null;
  enabled: boolean;
  budget: number;
  daily_loss_pct: number;
  minute: boolean;
  both: boolean;
  currency: string;
  equity: number;
  pnl: number;
  day_pnl: number;
  day: BotDay;
  paused: boolean;
  checked_at: string | null;
  next_check: number;
  headline: string | null;
  readings: BotReading[];
  diary: { at: string; kind: "buy" | "sell" | "wait" | "pause" | "on" | "off" | "liquidated"; symbol: string | null; text: string }[];
  now: {
    at: number | null;
    leader: { up: number; down: number } | null;
    leader_needed: number;
    coins: { symbol: string; side: 1 | -1; score: number; price: number; checks: BotReading["checks"] }[];
  };
  open: { symbol: string }[];
  needed: number;
  risk_pct: number;
  }

export interface LeverageTrade {
  id: number;
  symbol: string;
  side: 1 | -1;
  status: "open" | "closed";
  leverage: number;
  qty: number;
  entry_price: number;
  stop_loss: number;
  fees: number;
  funding: number;
  pnl: number;
  why: string;
  opened_at: string;
  mark?: number;
  value?: number;
  exit_price?: number;
  exit_label?: string;
  closed_at?: string;
  /** Solo en las cerradas. */
  moved?: number;
  story?: string;
  saw?: string[];
}

interface ForecastSide {
  trades: number;
  wins: number;
  mean_pct: number;
}

/** La IA a prueba: predice y no opera. */
export interface ForecastView {
  needed: number;
  closed: number;
  open: number;
  since: number | null;
  over: boolean;
  passed: boolean;
  headline: string;
  ai: ForecastSide | null;
  way: ForecastSide | null;
  diff_pct: number | null;
  error_pct: number | null;
  recent: { id: number; symbol: string; side: 1 | -1; at: number; expected_pct: number; ai: boolean; way: boolean; late: boolean; result_pct: number | null }[];
}

/** Lo cerrado en las últimas 24 horas. */
export interface BotDay {
  closed: number;
  wins: number;
  pnl: number;
  costs: number;
  text: string;
}

interface LevelResult {
  final: number;
  drawdown_pct: number;
  worst_day_pct: number;
  lose_pct: number;
  half_pct: number;
  last_year: number;
}

interface LevelPair {
  own: LevelResult;
  new: LevelResult;
}

export interface DailyView extends BotBase {
  leverage: number;
  run: number;
  moved: number;
  margin: number;
  fees: number;
  funding: number;
  liquidation_drop_pct: number | null;
  liquidated: boolean;
  open: LeverageTrade[];
  closed: LeverageTrade[];
  fee_pct: number;
  maintenance_pct: number;
  levels: number[];
  evidence: {
    budget: number;
    funding_day_pct: number;
    levels: { leverage: number; both: LevelPair; up: LevelPair }[];
  };
}

export interface GoalView extends Omit<BotBase, "now" | "minute" | "both" | "readings" | "needed" | "risk_pct" | "daily_loss_pct" | "paused" | "diary" | "next_check"> {
  goal: number;
  ruin: number;
  best: number;
  moved: number;
  margin: number;
  fees: number;
  funding: number;
  liquidation_drop_pct: number | null;
  attempt: number;
  attempts: { number: number; result: "goal" | "ruin" | "manual"; final: number; best: number; trades: number; started: string; ended: string }[];
  reached: boolean;
  way: string;
  changes: { at: string; from: string; to: string; text: string }[];
  learned: { at: string; symbol: string; pnl: number; text: string }[];
  review: { at: string; text: string; rows: { way: string; first: number; last: number; current: boolean }[] } | null;
  lessons: LessonGroups;
  open: LeverageTrade[];
  closed: LeverageTrade[];
  readings: SideReading[];
  markets: number;
  fee_tokens_pct: number;
  diary: { at: string; kind: BotBase["diary"][number]["kind"] | "learn" | "goal"; symbol: string | null; text: string }[];
  fee_pct: number;
  evidence: { start: number; goal: number; ruin: number; groups: number; periods: { name: string; reach: number; ruin: number; days: number; ruin_days: number }[] };
}

export interface FastView {
  day: BotDay;
  enabled: boolean;
  leverage: number;
  levels: number[];
  currency: string;
  budget: number;
  equity: number;
  pnl: number;
  moved: number;
  margin: number;
  fees: number;
  funding: number;
  ruin: number;
  best: number;
  liquidation_drop_pct: number | null;
  attempt: number;
  attempts: { number: number; result: "ruin" | "manual"; final: number; trades: number; wins: number; leverage: number; best: number; lasted: string; started: string; ended: string }[];
  late_since: number | null;
  checked_at: string | null;
  headline: string | null;
  market_open: boolean;
  reopens: number | null;
  spreads: { name: string; pct: number; leverage: number }[];
  readings: { symbol: string; name: string; side: -1 | 0 | 1; checks: string[]; action: "hold" | "wait" | "none"; text: string; price: number | null }[];
  open: LeverageTrade[];
  closed: LeverageTrade[];
  diary: { at: string; kind: string; symbol: string | null; text: string }[];
  lessons: LessonGroups;
  evidence: {
    trades: number;
    days: number;
    per_day: number;
    wins: number;
    accounts: number;
    levels: { leverage: number; lost: number; day: number; week: number; month: number; days: number; doubled: number; eightfold: number; best: number; top: number; trades: number }[];
  };
}

export interface LessonGroups {
  total: Omit<LessonGroup, "name">;
  kind?: LessonGroup[];
  market?: LessonGroup[];
  side: LessonGroup[];
  clear: LessonGroup[];
  coin: LessonGroup[];
}

export interface LessonGroup {
  name: string;
  trades: number;
  wins: number;
  pnl: number;
  fees: number;
}

interface PracticePeriod {
  final: number;
  drawdown_pct: number;
  worst_day_pct: number;
  trades_day: number;
  win_pct: number;
  fees: number;
}

export interface SideReading {
  symbol: string;
  up: number;
  down: number;
  action: BotReading["action"] | "closed";
  text: string;
  price: number | null;
  checks: string[];
  name?: string | null;
}

export interface PracticeView extends Omit<BotBase, "now" | "minute" | "both" | "readings" | "next_check"> {
  run: number;
  moved: number;
  margin: number;
  fees: number;
  funding: number;
  liquidated: boolean;
  open: LeverageTrade[];
  closed: LeverageTrade[];
  fee_pct: number;
  readings: SideReading[];
  lessons: LessonGroups & {
    size: { checks: number; size: number }[];
    memory: { own: number; total: number };
    saved: number;
  };
  evidence: { budget: number; last: PracticePeriod; past: PracticePeriod };
}

export type MoveGroup = "up_strong" | "up_huge" | "down_strong" | "down_huge" | "usual";
/** Precio `h` horas después de casos parecidos: `up` de cada 100 más altos, y lo típico (`mid`) con uno de cada diez peores y mejores. */
export interface MoveAfter { h: number; n: number; up: number; low: number; mid: number; high: number }
export interface MoveRow {
  symbol: string;
  time: number;
  side: "up" | "down";
  huge: boolean;
  group: MoveGroup;
  headline: string;
  change_pct: number;
  times: number;
  usual_pct: number;
  before: number;
  price: number;
  now: number | null;
  since_pct: number | null;
  facts: string[];
  news: { title: string; url: string; source: string; published_at: string }[];
}
export interface MovesView {
  checked_at: number | null;
  watched: number;
  without_history: string[];
  simulated: boolean;
  recent_hours: number;
  limits: { strong: number; huge: number; min_pct: number; busy: number };
  moves: MoveRow[];
  now: { symbol: string; change_pct: number; times: number; usual_pct: number; seen: number }[];
  evidence: {
    from: number; to: number; coins: number; after: Record<MoveGroup, MoveAfter[]>;
    rules_from: number; rules_to: number; budget: number; cost_pct: number;
    rules: { name: string; hours: number; trades: number; win_rate: number; mean_pct: number; final: number }[];
  };
}
