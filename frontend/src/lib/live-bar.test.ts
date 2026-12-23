import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { nextBar } from "./live-bar";
import { BUNDLED } from "./logos";

const loaded: [number, number, number, number, number, number] = [600, 100, 105, 99, 101, 5];
const at = (last: number, received_at: number) => ({ last, received_at });

describe("vela en curso", () => {
  it("mueve el cierre y conserva los extremos entre cargas", () => {
    const up = nextBar(loaded, null, at(110, 610), null, 60);
    expect(up).toEqual({ time: 600, open: 100, high: 110, low: 99, close: 110 });
    expect(nextBar(loaded, up, at(103, 611), 110, 60)).toEqual({ time: 600, open: 100, high: 110, low: 99, close: 103 });
  });
  it("empieza la vela siguiente solo con una operación nueva", () => {
    expect(nextBar(loaded, null, at(101, 661), 101, 60)?.time).toBe(600);
    expect(nextBar(loaded, null, at(102, 661), 101, 60)).toEqual({ time: 660, open: 102, high: 102, low: 102, close: 102 });
  });
  it("adopta la vela cargada cuando es más reciente", () => {
    const old = { time: 540, open: 1, high: 1, low: 1, close: 1 };
    expect(nextBar(loaded, old, at(104, 605), 101, 60)).toEqual({ time: 600, open: 100, high: 105, low: 99, close: 104 });
  });
});

it("cada logotipo incluido tiene su archivo", () => {
  expect(BUNDLED.size).toBeGreaterThan(100);
  for (const name of BUNDLED) expect(existsSync(`public/logos/${name}.svg`), name).toBe(true);
});
