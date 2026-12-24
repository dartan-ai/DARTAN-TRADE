import type { Quote } from "./types";

/** Cada cuántos segundos cambian los precios en pantalla. */
export type Speed = 1 | 5;
export const SPEEDS: Speed[] = [1, 5];
export const toSpeed = (v: unknown): Speed => (v === 5 ? 5 : 1);

/** El servidor envía algo cada 5 s como máximo; con más silencio, la conexión está muerta aunque no se haya cerrado. */
export const SILENCE = 15_000;
const MAX_WAIT = 10_000;
/** Los mensajes llegan cada segundo con algo de desfase: sin este margen, a veces se saltaría uno. */
const SLACK = 250;

/** Precios en memoria fuera de React: solo se vuelve a pintar lo que muestra el activo que cambia. */
export class QuoteStore {
  private quotes = new Map<string, Quote>();
  private waiting = new Map<string, Quote>();
  private listeners = new Map<string, Set<() => void>>();
  private timer: ReturnType<typeof setTimeout> | undefined;
  private shownAt = 0;
  private newest = 0;
  private speed: Speed = 1;
  /** Cuándo llegó el último precio nuevo, con el reloj de este dispositivo. */
  lastAt: number | null = null;

  setSpeed(speed: Speed) {
    if (speed === this.speed) return;
    this.speed = speed;
    this.show();
  }

  put(list: Quote[]) {
    // Al reconectar, el servidor repite los precios que ya tenía: esos no cuentan como nuevos.
    const newest = list.reduce((max, q) => Math.max(max, q.received_at), 0);
    if (newest > this.newest) {
      this.newest = newest;
      this.lastAt = Date.now();
    }
    for (const q of list) this.waiting.set(q.symbol, q);
    const wait = this.speed === 1 ? 0 : this.shownAt + this.speed * 1000 - SLACK - Date.now();
    if (wait <= 0) this.show();
    else this.timer ??= setTimeout(() => this.show(), wait);
  }

  private show() {
    clearTimeout(this.timer);
    this.timer = undefined;
    if (!this.waiting.size) return;
    this.shownAt = Date.now();
    const batch = this.waiting;
    this.waiting = new Map();
    for (const [symbol, q] of batch) this.quotes.set(symbol, q);
    for (const symbol of batch.keys()) this.listeners.get(symbol)?.forEach((f) => f());
  }

  get = (symbol: string) => this.quotes.get(symbol);
  on(symbol: string, f: () => void) {
    const set = this.listeners.get(symbol) ?? new Set();
    this.listeners.set(symbol, set.add(f));
    return () => void set.delete(f);
  }
}

type Handlers = { onMessage: (topic: string, data: unknown) => void; onState: (connected: boolean) => void; onLost: () => void };

/** Conexión con el servidor que se rehace sola. En el móvil se corta al bloquear la pantalla o cambiar de red, a menudo sin aviso. */
export class Feed {
  private ws: WebSocket | null = null;
  private retry: ReturnType<typeof setTimeout> | undefined;
  private watchdog: ReturnType<typeof setTimeout> | undefined;
  private attempts = 0;
  private heard = 0;

  constructor(private url: string, private on: Handlers) {}

  open = () => {
    clearTimeout(this.retry);
    const ws = new WebSocket(this.url);
    this.ws = ws;
    this.listen();
    ws.onopen = () => {
      this.attempts = 0;
      this.listen();
      this.on.onState(true);
    };
    ws.onmessage = (e) => {
      this.listen();
      const { topic, data } = JSON.parse(e.data);
      this.on.onMessage(topic, data);
    };
    ws.onclose = this.lost;
  };

  /** Al volver a la aplicación o recuperar la red no se espera al siguiente intento. */
  wake = () => {
    if (this.ws?.readyState === WebSocket.OPEN && Date.now() - this.heard < 6000) return;
    if (this.ws?.readyState === WebSocket.CONNECTING && Date.now() - this.heard < 3000) return;
    this.discard();
    this.attempts = 0;
    this.on.onState(false);
    this.open();
  };

  stop() {
    clearTimeout(this.retry);
    this.discard();
  }

  private listen() {
    this.heard = Date.now();
    clearTimeout(this.watchdog);
    this.watchdog = setTimeout(this.lost, SILENCE);
  }

  /** Sin red, el navegador puede tardar mucho en dar por cerrada la conexión: se abandona sin esperarle. */
  private discard() {
    clearTimeout(this.watchdog);
    if (!this.ws) return;
    this.ws.onopen = this.ws.onmessage = this.ws.onclose = null;
    this.ws.close();
    this.ws = null;
  }

  private lost = () => {
    this.discard();
    this.on.onState(false);
    this.retry = setTimeout(this.open, Math.min(MAX_WAIT, 1000 * 2 ** this.attempts++));
    this.on.onLost();
  };
}
