import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Feed, QuoteStore, SILENCE, toSpeed } from "./feed";
import type { Quote } from "./types";

const quote = (mark: number, received_at = mark) => ({ symbol: "BTC/USD", mark, received_at }) as Quote;

beforeEach(() => void vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("ritmo de los precios", () => {
  const changes = (speed: 1 | 5) => {
    const store = new QuoteStore();
    store.setSpeed(speed);
    const seen: number[] = [];
    store.on("BTC/USD", () => seen.push(store.get("BTC/USD")!.mark));
    for (let i = 1; i <= 11; i++) {
      store.put([quote(i)]);
      vi.advanceTimersByTime(1000);
    }
    return { store, seen };
  };
  it("con 1 s se ve cada precio", () => expect(changes(1).seen).toHaveLength(11));
  it("con 5 s se ve el último de cada 5 segundos", () => expect(changes(5).seen).toEqual([1, 5, 10]));
  it("al volver a 1 s se ve enseguida lo que esperaba", () => {
    const { store } = changes(5);
    expect(store.get("BTC/USD")!.mark).toBe(10);
    store.setSpeed(1);
    expect(store.get("BTC/USD")!.mark).toBe(11);
  });
  it("los precios repetidos al reconectar no cuentan como nuevos", () => {
    const { store } = changes(1);
    const at = store.lastAt;
    vi.advanceTimersByTime(30_000);
    store.put([quote(11)]);
    expect(store.lastAt).toBe(at);
  });
  it("una preferencia estropeada vuelve a 1 s", () => expect([toSpeed("x"), toSpeed(5), toSpeed(null)]).toEqual([1, 5, 1]));
});

describe("conexión", () => {
  class Socket {
    static CONNECTING = 0;
    static OPEN = 1;
    static all: Socket[] = [];
    readyState = 0;
    onopen: (() => void) | null = null;
    onmessage: ((e: { data: string }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor() {
      Socket.all.push(this);
    }
    accept() {
      this.readyState = 1;
      this.onopen?.();
    }
    close() {} // como en un móvil sin red: el cierre no llega nunca
  }
  const start = () => {
    Socket.all = [];
    vi.stubGlobal("WebSocket", Socket);
    const states: boolean[] = [];
    const feed = new Feed("ws://pc/api/ws", { onMessage: () => {}, onLost: () => {}, onState: (v) => states.push(v) });
    feed.open();
    Socket.all[0]!.accept();
    return { feed, states };
  };
  it("rehace una conexión muda aunque nadie la cierre", () => {
    const { states } = start();
    vi.advanceTimersByTime(SILENCE + 1000);
    expect(Socket.all).toHaveLength(2);
    expect(states).toEqual([true, false]);
  });
  it("al volver a la aplicación reconecta sin esperar", () => {
    const { feed } = start();
    vi.advanceTimersByTime(7000);
    feed.wake();
    expect(Socket.all).toHaveLength(2);
  });
  it("no toca una conexión que funciona", () => {
    const { feed } = start();
    vi.advanceTimersByTime(4000);
    Socket.all[0]!.onmessage?.({ data: '{"topic":"ping","data":null}' });
    vi.advanceTimersByTime(4000);
    feed.wake();
    expect(Socket.all).toHaveLength(1);
  });
  it("al cerrar la aplicación no vuelve a conectar", () => {
    const { feed } = start();
    feed.stop();
    vi.advanceTimersByTime(60_000);
    expect(Socket.all).toHaveLength(1);
  });
});
