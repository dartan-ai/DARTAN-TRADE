import type { IChartApi, IPrimitivePaneView, ISeriesApi, ISeriesPrimitive, Logical, SeriesAttachedParameter, SeriesType, Time } from "lightweight-charts";
import { type Drawing, duration, measure, type Point, type Tool, toLogical } from "@/lib/drawings";
import { pct, price } from "@/lib/format";

const COLOR = "#f5b52e";
type Shape = { kind: Tool; a: Point; b?: Point };

/** Pinta los dibujos encima de las velas. No añade puntos a la escala de tiempo, así que no altera el gráfico. */
export class DrawingLayer implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType> | null = null;
  private redraw: () => void = () => undefined;
  private shapes: Shape[] = [];
  private times: number[] = [];
  private size = 60;
  private readonly views: IPrimitivePaneView[] = [
    {
      zOrder: () => "top",
      renderer: () => ({
        draw: (target) =>
          target.useMediaCoordinateSpace(({ context, mediaSize }) => {
            for (const s of this.shapes) this.paint(context, mediaSize.width, s);
          }),
      }),
    },
  ];

  attached(p: SeriesAttachedParameter<Time>) {
    this.chart = p.chart as IChartApi;
    this.series = p.series as ISeriesApi<SeriesType>;
    this.redraw = p.requestUpdate;
  }
  detached() {
    this.chart = this.series = null;
  }
  paneViews = () => this.views;

  setTimes(times: number[], size: number) {
    this.times = times;
    this.size = size;
    this.redraw();
  }
  show(drawings: Drawing[], pending: Shape | null) {
    this.shapes = pending ? [...drawings, pending] : drawings;
    this.redraw();
  }

  private at(p: Point): [number, number] | null {
    // La librería solo sitúa posiciones enteras: entre dos velas se interpola aquí.
    const logical = toLogical(this.times, this.size, p.time), i = Math.floor(logical);
    const x = this.chart?.timeScale().logicalToCoordinate(i as Logical);
    const next = this.chart?.timeScale().logicalToCoordinate((i + 1) as Logical);
    const y = this.series?.priceToCoordinate(p.price);
    return x == null || next == null || y == null ? null : [x + (next - x) * (logical - i), y];
  }

  private paint(c: CanvasRenderingContext2D, width: number, s: Shape) {
    const a = this.at(s.a), b = s.b ? this.at(s.b) : null;
    if (!a) return;
    c.save();
    c.strokeStyle = c.fillStyle = COLOR;
    c.lineWidth = 2;
    c.font = "600 12px 'Archivo Variable', system-ui, sans-serif";
    if (s.kind === "level") {
      c.beginPath();
      c.moveTo(0, a[1]);
      c.lineTo(width, a[1]);
      c.stroke();
      c.fillText(price(s.a.price), 8, a[1] - 6);
    } else {
      if (b) {
        c.beginPath();
        if (s.kind === "measure") c.setLineDash([5, 4]);
        c.moveTo(...a);
        c.lineTo(...b);
        c.stroke();
        c.setLineDash([]);
      }
      for (const p of [a, b]) {
        if (!p) continue;
        c.beginPath();
        c.arc(p[0], p[1], 3.5, 0, Math.PI * 2);
        c.fill();
      }
      if (b && s.b && s.kind === "measure") {
        const m = measure(s.a, s.b);
        const text = `${pct(m.pct, true)}  ·  ${duration(m.seconds)}`;
        const w = c.measureText(text).width + 16;
        const x = Math.max(4, Math.min(width - w - 4, b[0] + 10)), y = Math.max(4, b[1] - 32);
        c.beginPath();
        c.roundRect(x, y, w, 24, 6);
        c.fill();
        c.fillStyle = "#1a1205";
        c.fillText(text, x + 8, y + 16);
      }
    }
    c.restore();
  }
}
