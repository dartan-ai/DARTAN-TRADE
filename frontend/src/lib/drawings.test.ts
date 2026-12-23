import { expect, test } from "vitest";
import { duration, measure, toLogical, toTime } from "./drawings";

const times = [0, 3600, 7200, 14400]; // falta la vela de las 3:00

test("una hora se coloca entre sus velas, también con huecos y fuera del gráfico", () => {
  expect(toLogical(times, 3600, 3600)).toBe(1);
  expect(toLogical(times, 3600, 5400)).toBe(1.5);
  expect(toLogical(times, 3600, 10800)).toBe(2.5);
  expect(toLogical(times, 3600, 18000)).toBe(4);
  expect(toLogical(times, 3600, -3600)).toBe(-1);
  expect(toLogical([], 3600, 1)).toBe(0);
});

test("al dibujar se ajusta a la vela más cercana", () => {
  expect(toTime(times, 3600, 1.4)).toBe(3600);
  expect(toTime(times, 3600, 5)).toBe(21600);
  expect(toTime(times, 3600, -1)).toBe(-3600);
});

test("medir da la variación y el tiempo en cualquier sentido", () => {
  expect(measure({ time: 7200, price: 100 }, { time: 0, price: 110 })).toEqual({ change: 10, pct: expect.closeTo(10), seconds: 7200 });
  expect([duration(1800), duration(5400), duration(90000), duration(172800)]).toEqual(["30 min", "1 h 30 min", "1 d 1 h", "2 d"]);
});
