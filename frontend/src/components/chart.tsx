"use client";

import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, createChart, createSeriesMarkers, HistogramSeries, type IChartApi, type IPriceLine,
  type ISeriesApi, type ISeriesMarkersPluginApi, LineSeries, LineStyle, type SeriesType, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";
import { money, num, price, priceDecimals } from "@/lib/format";
import { type Drawing, type Point, POINTS, type Tool, toTime } from "@/lib/drawings";
import { useQuote } from "@/lib/live";
import { type LiveBar, nextBar, TF_SECONDS } from "@/lib/live-bar";
import type { CandleData, MarketState, Position, Signal } from "@/lib/types";
import { DrawingLayer } from "./chart-drawings";
import { cx } from "./ui";

const C = { up: "#1fb586", down: "#e5484d", grid: "#1f2940", line: "#2b3650", text: "#b4c0d3", panel: "#141b2b", info: "#6aa9ff", soft: "#8c9ab1" };

export const OVERLAYS = {
  ema9: { label: "EMA 9", color: "#338ced" },
  ema21: { label: "EMA 21", color: "#e76624" },
  ema50: { label: "EMA 50", color: "#9887ef" },
  ema200: { label: "EMA 200", color: "#d28e05" },
  sma20: { label: "SMA 20", color: "#e24d8b" },
  bb: { label: "Bollinger", color: "#7f8fa6" },
  vwap: { label: "VWAP", color: "#c9d4e3" },
  levels: { label: "Soportes y resistencias", color: "#7f8fa6" },
  fib: { label: "Fibonacci", color: "#7f8fa6" },
} as const;
export const PANES = { volume: "Volumen", rsi: "RSI", macd: "MACD", adx: "ADX", atr: "ATR", obv: "OBV" } as const;
export type StudyId = keyof typeof OVERLAYS | keyof typeof PANES;
export const DEFAULT_STUDIES: StudyId[] = ["ema50", "volume"];

const LINES: Record<string, { key: string; color: string; dashed?: boolean }[]> = {
  ema9: [{ key: "ema9", color: OVERLAYS.ema9.color }],
  ema21: [{ key: "ema21", color: OVERLAYS.ema21.color }],
  ema50: [{ key: "ema50", color: OVERLAYS.ema50.color }],
  ema200: [{ key: "ema200", color: OVERLAYS.ema200.color }],
  sma20: [{ key: "sma20", color: OVERLAYS.sma20.color }],
  bb: [
    { key: "bb_upper", color: OVERLAYS.bb.color },
    { key: "bb_mid", color: OVERLAYS.bb.color, dashed: true },
    { key: "bb_lower", color: OVERLAYS.bb.color },
  ],
  vwap: [{ key: "vwap", color: OVERLAYS.vwap.color, dashed: true }],
  rsi: [{ key: "rsi", color: "#9887ef" }],
  macd: [
    { key: "macd", color: "#338ced" },
    { key: "macd_signal", color: "#e76624" },
  ],
  adx: [
    { key: "adx", color: "#d28e05" },
    { key: "plus_di", color: C.up, dashed: true },
    { key: "minus_di", color: C.down, dashed: true },
  ],
  atr: [{ key: "atr", color: "#338ced" }],
  obv: [{ key: "obv", color: "#338ced" }],
};
const GUIDES: Record<string, number[]> = { rsi: [70, 30], adx: [20] };
const PANE_IDS = ["rsi", "macd", "adx", "atr", "obv"] as const;

const local = (t: number, daily: boolean) =>
  new Date(t * 1000).toLocaleString("es-ES", daily ? { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" } : { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });

function options(daily: boolean) {
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: C.panel },
      textColor: C.text,
      fontFamily: "Archivo Variable, system-ui, sans-serif",
      fontSize: 11,
      panes: { separatorColor: C.line, separatorHoverColor: C.line },
    },
    grid: { vertLines: { color: C.grid }, horzLines: { color: C.grid } },
    crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderColor: C.line },
    timeScale: {
      borderColor: C.line,
      timeVisible: !daily,
      rightOffset: 4,
      // Las velas llevan hora UTC; el eje la muestra en la zona horaria del usuario.
      tickMarkFormatter: (t: number, kind: number) => {
        const d = new Date(t * 1000);
        const tz = daily ? { timeZone: "UTC" } : {};
        if (kind === 0) return d.toLocaleDateString("es-ES", { year: "numeric", ...tz });
        if (kind === 1) return d.toLocaleDateString("es-ES", { month: "short", ...tz });
        if (kind === 2) return d.toLocaleDateString("es-ES", { day: "numeric", month: "short", ...tz });
        return d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
      },
    },
    localization: { locale: "es-ES", timeFormatter: (t: number) => local(t, daily) },
  };
}

const NONE: Drawing[] = [];

export function PriceChart({
  data, studies, state, signals = [], position, className, drawings = NONE, tool = null, onDraw,
}: { data: CandleData; studies: StudyId[]; state?: MarketState | null; signals?: Signal[]; position?: Position; className?: string; drawings?: Drawing[]; tool?: Tool | null; onDraw?: (a: Point, b?: Point) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef(new Map<string, ISeriesApi<SeriesType>>());
  const lines = useRef<IPriceLine[]>([]);
  const markers = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const layer = useRef<DrawingLayer | null>(null);
  const drawing = useRef({ drawings, tool, onDraw, first: null as Point | null, measured: null as { kind: Tool; a: Point; b?: Point } | null });
  Object.assign(drawing.current, { drawings, tool, onDraw });
  const daily = data.timeframe === "1d" || data.timeframe === "1w";
  const key = `${data.symbol}|${data.timeframe}|${data.provider}|${[...studies].sort().join()}`;
  const decimals = priceDecimals(data.candles.at(-1)?.[4] ?? 1);
  const latest = useRef(data);
  latest.current = data;

  // La estructura solo se reconstruye al cambiar de activo, temporalidad, proveedor o estudios.
  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const c = createChart(el, options(daily));
    const map = new Map<string, ISeriesApi<SeriesType>>();
    const priceFormat = { type: "custom" as const, formatter: price, minMove: 10 ** -decimals };
    const candle = c.addSeries(CandlestickSeries, {
      upColor: C.up, downColor: C.down, wickUpColor: C.up, wickDownColor: C.down, borderVisible: false, priceFormat, priceLineVisible: false, lastValueVisible: false,
    });
    map.set("candle", candle);
    if (studies.includes("volume")) {
      const v = c.addSeries(HistogramSeries, { priceScaleId: "volume", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
      v.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
      candle.priceScale().applyOptions({ scaleMargins: { top: 0.06, bottom: 0.2 } });
      map.set("volume", v);
    }
    const quiet = { lineWidth: 2 as const, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3 };
    for (const id of studies)
      if (id in OVERLAYS)
        for (const l of LINES[id] ?? [])
          map.set(l.key, c.addSeries(LineSeries, { ...quiet, lineWidth: id === "bb" ? 1 : 2, color: l.color, lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid, priceFormat }));
    let pane = 1;
    for (const id of PANE_IDS) {
      if (!studies.includes(id)) continue;
      if (id === "macd") map.set("macd_hist", c.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false, priceFormat }, pane));
      const fmt = id === "rsi" || id === "adx" ? { type: "custom" as const, formatter: (v: number) => num(v, 1), minMove: 0.1 } : id === "obv" ? { type: "volume" as const } : priceFormat;
      for (const [i, l] of (LINES[id] ?? []).entries()) {
        const s = c.addSeries(LineSeries, { ...quiet, lineWidth: l.dashed ? 1 : 2, color: l.color, lastValueVisible: i === 0, priceFormat: fmt }, pane);
        if (i === 0) for (const g of GUIDES[id] ?? []) s.createPriceLine({ price: g, color: C.soft, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "" });
        map.set(l.key, s);
      }
      c.panes()[pane]?.setStretchFactor(0.24);
      pane++;
    }
    c.panes()[0]?.setStretchFactor(1);
    c.subscribeCrosshairMove((p) => {
      const t = p.time as number | undefined;
      const i = t === undefined ? -1 : latest.current.candles.findIndex((x) => x[0] === t);
      setHover(i >= 0 ? i : null);
    });
    layer.current = new DrawingLayer();
    candle.attachPrimitive(layer.current);
    const point = (e: MouseEvent): Point | null => {
      const box = el.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
      if (x < 0 || y < 0 || x > c.timeScale().width() || y > (c.panes()[0]?.getHeight() ?? 0)) return null;
      const value = candle.coordinateToPrice(y), logical = c.timeScale().coordinateToLogical(x);
      const { candles, timeframe } = latest.current;
      return value === null || logical === null ? null : { time: toTime(candles.map((v) => v[0]), TF_SECONDS[timeframe], logical), price: value };
    };
    // Clics propios del navegador: la librería se queda los que van seguidos, por si son un doble clic.
    let down = { x: 0, y: 0 };
    const pressed = (e: PointerEvent) => (down = { x: e.clientX, y: e.clientY });
    const clicked = (e: MouseEvent) => {
      if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) return; // era un arrastre
      const d = drawing.current, at = d.tool && point(e);
      if (!d.tool || !at) return;
      if (POINTS[d.tool] === 2 && !d.first) {
        d.first = at;
        d.measured = null;
        layer.current?.show(d.drawings, { kind: d.tool, a: at });
        return;
      }
      const a = d.first ?? at;
      d.first = null;
      if (d.tool === "measure") {
        d.measured = { kind: "measure", a, b: at };
        layer.current?.show(d.drawings, d.measured);
      } else d.onDraw?.(a, d.tool === "line" ? at : undefined);
    };
    const moved = (e: PointerEvent) => {
      const d = drawing.current, at = d.tool && d.first ? point(e) : null;
      if (at && d.first && d.tool) layer.current?.show(d.drawings, { kind: d.tool, a: d.first, b: at });
    };
    el.addEventListener("pointerdown", pressed, true);
    el.addEventListener("pointermove", moved);
    el.addEventListener("click", clicked);
    chart.current = c;
    series.current = map;
    markers.current = createSeriesMarkers(candle, []);
    lines.current = [];
    return () => {
      el.removeEventListener("pointerdown", pressed, true);
      el.removeEventListener("pointermove", moved);
      el.removeEventListener("click", clicked);
      c.remove();
      chart.current = null;
      series.current = new Map();
      markers.current = null;
      layer.current = null;
      drawing.current.first = drawing.current.measured = null;
      lines.current = [];
      nowLine.current = null;
      setHover(null);
    };
    // `key` resume activo, temporalidad, proveedor y estudios.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, daily, decimals]);

  // Al cambiar de herramienta se abandona lo que estuviera a medias.
  useEffect(() => {
    drawing.current.first = drawing.current.measured = null;
  }, [tool]);
  useEffect(() => {
    layer.current?.setTimes(data.candles.map((c) => c[0]), TF_SECONDS[data.timeframe]);
    layer.current?.show(drawings, drawing.current.measured);
  }, [data, drawings, tool, key]);

  const fitted = useRef("");
  useEffect(() => {
    const map = series.current;
    const time = (i: number) => data.candles[i]![0] as UTCTimestamp;
    map.get("candle")?.setData(data.candles.map(([t, open, high, low, close]) => ({ time: t as UTCTimestamp, open, high, low, close })));
    map.get("volume")?.setData(data.candles.map((c) => ({ time: c[0] as UTCTimestamp, value: c[5], color: c[4] >= c[1] ? `${C.up}66` : `${C.down}66` })));
    for (const [name, values] of Object.entries(data.indicators)) {
      const s = map.get(name);
      if (!s) continue;
      // El hueco del calentamiento se deja vacío: nunca se dibuja como cero.
      s.setData(values.map((v, i) => (v === null ? { time: time(i) } : name === "macd_hist" ? { time: time(i), value: v, color: v >= 0 ? `${C.up}aa` : `${C.down}aa` } : { time: time(i), value: v })));
    }
    if (fitted.current !== key && data.candles.length) {
      fitted.current = key;
      const n = data.candles.length;
      chart.current?.timeScale().setVisibleLogicalRange({ from: n - Math.min(n, 140), to: n + 4 });
    }
  }, [data, key]);

  useEffect(() => {
    const candle = series.current.get("candle");
    if (!candle) return;
    for (const l of lines.current) candle.removePriceLine(l);
    lines.current = [];
    const add = (p: number, color: string, title: string, style = LineStyle.Dashed) =>
      lines.current.push(candle.createPriceLine({ price: p, color, title, lineWidth: 1, lineStyle: style, axisLabelVisible: true }));
    if (studies.includes("levels") && state) {
      for (const l of state.supports) add(l.price, C.up, `Soporte ×${l.touches}`);
      for (const l of state.resistances) add(l.price, C.down, `Resistencia ×${l.touches}`);
    }
    if (studies.includes("fib") && state?.fibonacci) for (const l of state.fibonacci.levels) add(l.price, C.soft, `Fib ${num(l.ratio, 3)}`, LineStyle.Dotted);
    if (position) {
      add(position.entry_price, C.info, "Entrada", LineStyle.Solid);
      add(position.stop_loss, C.down, "Stop", LineStyle.Solid);
      if (position.take_profit) add(position.take_profit, C.up, "Objetivo", LineStyle.Solid);
    }
  }, [studies, state, position, key]);

  useEffect(() => {
    const first = data.candles[0]?.[0] ?? 0;
    markers.current?.setMarkers(
      signals
        .filter((s) => s.symbol === data.symbol && s.timeframe === data.timeframe && s.provider === data.provider && s.candle_time >= first)
        .sort((a, b) => a.candle_time - b.candle_time)
        .map((s) => ({
          time: s.candle_time as UTCTimestamp,
          position: s.direction === "long" ? ("belowBar" as const) : ("aboveBar" as const),
          shape: s.direction === "long" ? ("arrowUp" as const) : ("arrowDown" as const),
          color: s.direction === "long" ? C.up : C.down,
          text: String(s.score),
        })),
    );
  }, [signals, data, key]);

  // La vela en curso se mueve con cada precio del mismo proveedor, sin mezclar mercados.
  // Entre dos cargas de velas se acumulan aquí los extremos y, si cierra la vela, se empieza la siguiente.
  const quote = useQuote(data.symbol);
  const building = useRef<{ key: string; bar: LiveBar | null; last: number | null }>({ key: "", bar: null, last: null });
  const nowLine = useRef<IPriceLine | null>(null);
  useEffect(() => {
    const last = data.candles.at(-1);
    const candle = series.current.get("candle");
    if (!quote || !last || !candle || quote.provider !== data.provider || quote.market !== data.market) return;
    if (building.current.key !== key) building.current = { key, bar: null, last: null };
    const b = building.current;
    b.bar = nextBar(last, b.bar, quote, b.last, TF_SECONDS[data.timeframe]);
    b.last = quote.last;
    if (b.bar) candle.update({ ...b.bar, time: b.bar.time as UTCTimestamp });
    // La vela solo refleja operaciones reales. Esta línea es el precio en vivo y se mueve también entre operaciones.
    const line = { price: quote.mark, color: quote.mark >= (b.bar?.open ?? last[1]) ? C.up : C.down };
    if (nowLine.current) nowLine.current.applyOptions(line);
    else nowLine.current = candle.createPriceLine({ ...line, title: "Ahora", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true });
  }, [quote, data, key]);

  const i = hover !== null && hover < data.candles.length ? hover : data.candles.length - 1;
  const row = data.candles[i];
  const legend = useMemo(
    () =>
      studies.flatMap((id): { label: string; color: string; keys: string[] }[] =>
        id === "bb"
          ? [{ label: "BB", color: OVERLAYS.bb.color, keys: ["bb_lower", "bb_upper"] }]
          : id in OVERLAYS && LINES[id]
            ? [{ label: OVERLAYS[id as keyof typeof OVERLAYS].label, color: OVERLAYS[id as keyof typeof OVERLAYS].color, keys: [id as string] }]
            : [],
      ),
    [studies],
  );
  const v = (k: string) => data.indicators[k]?.[i] ?? null;
  const lower = [
    studies.includes("rsi") && `RSI ${num(v("rsi"), 1)}`,
    studies.includes("macd") && `MACD ${price(v("macd"))}, señal ${price(v("macd_signal"))}`,
    studies.includes("adx") && `ADX ${num(v("adx"), 1)}`,
    studies.includes("atr") && `ATR ${price(v("atr"))}`,
  ].filter(Boolean) as string[];

  return (
    <div className={cx("flex flex-col", className)}>
      {row && (
        <div className="figures flex min-h-9 flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-3 py-1.5 text-xs text-soft">
          <span>{local(row[0], daily)}</span>
          <span>A {price(row[1])}</span>
          <span>Máx {price(row[2])}</span>
          <span>Mín {price(row[3])}</span>
          <span>
            C <span className={row[4] >= row[1] ? "text-up" : "text-down"}>{price(row[4])}</span>
          </span>
          {legend.map((l) => (
            <span key={l.label} className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-3" style={{ background: l.color }} aria-hidden />
              {l.label} {l.keys.map((k) => price(v(k))).join(" / ")}
            </span>
          ))}
          {lower.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </div>
      )}
      <div ref={host} className="min-h-0 flex-1" role="img" aria-label={`Gráfico de velas de ${data.symbol} en ${data.timeframe}. Último cierre ${price(data.candles.at(-1)?.[4])}`} />
    </div>
  );
}

export function EquityChart({ points, initial }: { points: { time: number; equity: number }[]; initial: number }) {
  const host = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ time: number; value: number } | null>(null);
  useEffect(() => {
    if (!host.current) return;
    const c = createChart(host.current, options(false));
    const s = c.addSeries(AreaSeries, {
      lineColor: C.info, lineWidth: 2, topColor: "#5a9ff533", bottomColor: "#5a9ff500", priceLineVisible: false,
      priceFormat: { type: "custom", formatter: (v: number) => money(v), minMove: 0.01 },
    });
    const byTime = new Map(points.map((p) => [p.time, p.equity]));
    s.setData([...byTime].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time: time as UTCTimestamp, value })));
    s.createPriceLine({ price: initial, color: C.soft, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "Capital inicial" });
    c.timeScale().fitContent();
    c.subscribeCrosshairMove((p) => {
      const value = p.time === undefined ? undefined : byTime.get(p.time as number);
      setAt(value === undefined ? null : { time: p.time as number, value });
    });
    return () => c.remove();
  }, [points, initial]);
  const shown = at ?? (points.length ? { time: points.at(-1)!.time, value: points.at(-1)!.equity } : null);
  return (
    <div>
      {shown && (
        <p className="figures px-4 pt-3 text-xs text-soft">
          {local(shown.time, false)}: <strong className="text-ink">{money(shown.value)}</strong>
        </p>
      )}
      <div ref={host} className="h-72" role="img" aria-label="Curva de capital de la cuenta simulada" />
    </div>
  );
}

/** Capital de la estrategia frente a comprar y mantener. Cada punto es [hora, estrategia, referencia]. */
export function BacktestChart({ curve, initial }: { curve: [number, number, number][]; initial: number }) {
  const host = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<[number, number, number] | null>(null);
  useEffect(() => {
    if (!host.current) return;
    const c = createChart(host.current, options(true));
    const common = { priceLineVisible: false, lastValueVisible: false, priceFormat: { type: "custom" as const, formatter: (v: number) => money(v), minMove: 0.01 } };
    const hold = c.addSeries(LineSeries, { ...common, color: C.soft, lineWidth: 1, lineStyle: LineStyle.Dashed });
    const own = c.addSeries(LineSeries, { ...common, color: C.info, lineWidth: 2 });
    own.setData(curve.map((p) => ({ time: p[0] as UTCTimestamp, value: p[1] })));
    hold.setData(curve.map((p) => ({ time: p[0] as UTCTimestamp, value: p[2] })));
    own.createPriceLine({ price: initial, color: C.line, lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false, title: "" });
    c.timeScale().fitContent();
    const byTime = new Map(curve.map((p) => [p[0], p]));
    c.subscribeCrosshairMove((p) => setAt((p.time !== undefined && byTime.get(p.time as number)) || null));
    return () => c.remove();
  }, [curve, initial]);
  const shown = at ?? curve.at(-1);
  if (!shown) return null;
  return (
    <div>
      <div className="figures flex flex-wrap gap-x-5 gap-y-1 px-4 pt-3 text-xs text-soft">
        <span>{local(shown[0], true)}</span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-info" aria-hidden /> Estrategia <strong className="text-ink">{money(shown[1])}</strong>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-4 border-t border-dashed border-faint" aria-hidden /> Comprar y mantener <strong className="text-ink">{money(shown[2])}</strong>
        </span>
      </div>
      <div ref={host} className="h-72" role="img" aria-label={`Curva de capital. Final de la estrategia ${money(curve.at(-1)?.[1])}, comprar y mantener ${money(curve.at(-1)?.[2])}`} />
    </div>
  );
}
